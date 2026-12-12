"""连接管理与迁移。

连接策略：每个 ``SqliteStore`` 实例维护**线程局部的持久连接**。
FastAPI 的同步依赖（鉴权）跑在 anyio 线程池、async 路由与投喂流水线跑在
事件循环线程、压测线程池各自成线程——每个线程复用自己的连接，避免在
9p/网络挂载上每请求反复 open/close SQLite 连接造成的拒纳延迟膨胀。
记账写操作仍由 :meth:`transaction` 的单事务 + 流水线级库锁保证原子与串行。
"""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from walseg.store.schema import COLUMN_MIGRATIONS, SCHEMA_SQL


class SqliteStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._tls = threading.local()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, check_same_thread=True, timeout=10.0)
        conn.row_factory = sqlite3.Row
        # 争用压测下多连接/多线程写同一库：等待写锁而不是立即 database is locked。
        conn.execute("PRAGMA busy_timeout=5000")
        # WAL 下 NORMAL 对进程崩溃安全（本任务第二轴是进程零崩溃而非掉电），
        # 并避免 9p/网络挂载上每次提交都 fsync 带来的拒纳中位延迟膨胀。
        conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    def _thread_conn(self) -> sqlite3.Connection:
        conn = getattr(self._tls, "conn", None)
        if conn is None:
            conn = self._connect()
            self._tls.conn = conn
        return conn

    def _init_db(self) -> None:
        conn = self._connect()
        try:
            conn.executescript(SCHEMA_SQL)
            self._migrate(conn)
            conn.commit()
        finally:
            conn.close()

    def _migrate(self, conn: sqlite3.Connection) -> None:
        for table, columns in COLUMN_MIGRATIONS.items():
            existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
            for name, decl in columns:
                if name not in existing:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
        # 旧 formal 段行回填正式页数，保证迁移后账实仍可核对。
        conn.execute(
            """
            UPDATE segment_files
            SET formal_page_count = page_count
            WHERE formal_status = 'formal' AND formal_page_count = 0
        """
        )

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """复用当前线程连接的读写上下文（成功提交、异常回滚，不关闭）。"""
        conn = self._thread_conn()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """单个连接、单个事务的工作单元（批量记账原子化）。"""
        conn = self._thread_conn()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    def close(self) -> None:
        conn = getattr(self._tls, "conn", None)
        if conn is not None:
            conn.close()
            self._tls.conn = None

    def execute(self, sql: str, params: tuple = ()) -> None:
        with self.connection() as conn:
            conn.execute(sql, params)

    def fetchone(self, sql: str, params: tuple = ()) -> sqlite3.Row | None:
        with self.connection() as conn:
            cur = conn.execute(sql, params)
            return cur.fetchone()

    def fetchall(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with self.connection() as conn:
            cur = conn.execute(sql, params)
            return list(cur.fetchall())
