window.WalsegIngestLane = {
  name: "WalsegIngestLane",
  props: { volumes: Array, selectedVol: String, lastJob: Object, policy: Object },
  emits: ["ingested"],
  data() {
    return { sourceName: "", strictCrc: true, busy: false, message: "", messageKind: "info" };
  },
  methods: {
    async submit(ev) {
      const file = this.$refs.file.files[0];
      if (!file) { this.message = "请选择段文件（夜班样本：fixtures/pages/page_torn_magic.bin = WS-TMG-01）"; this.messageKind = "bad"; return; }
      const fd = new FormData();
      fd.append("vol_key", this.selectedVol);
      fd.append("source_name", this.sourceName || file.name);
      fd.append("strict_crc", this.strictCrc ? "true" : "false");
      fd.append("file", file);
      this.busy = true;
      this.message = "";
      try {
        const res = await fetch("/api/ingest/upload", { method: "POST", body: fd, credentials: "include" });
        const data = await res.json();
        if (!data.ok) {
          this.message = data.message || "投喂失败";
          this.messageKind = "bad";
          return;
        }
        const o = data.outcome || {};
        this.messageKind = o.torn_magic_pages > 0 ? "warn" : "ok";
        this.message =
          "作业 " + o.job_key + " 完成：合规好页 " + (o.good_pages ?? 0) +
          " 页净增正式段卷；拒收坏页 " + (o.bad_pages ?? 0) +
          " 页（其中魔数撕裂 TORN_MAGIC " + (o.torn_magic_pages ?? 0) +
          " 页已精准剥离入隔离廊留证）。口径 " + (o.policy_path || "B_QUARANTINE_STRIP") +
          " · 作业耗时 " + (o.duration_ms ?? "?") + " ms";
        this.$emit("ingested", o);
      } catch (err) {
        this.message = "投喂请求异常：" + err;
        this.messageKind = "bad";
      } finally {
        this.busy = false;
      }
    },
    msgClass() {
      if (this.messageKind === "ok") return "tag-ok";
      if (this.messageKind === "bad") return "tag-bad";
      if (this.messageKind === "warn") return "tag-warn";
      return "muted";
    },
  },
  template: `
  <section class="panel">
    <h2>字节投喂</h2>
    <p class="muted">仅接受页长整数倍的原始段；walseg-01 定调（乙路径）：魔数四字节撕裂的定长页一律 TORN_MAGIC 剥离进隔离廊，同批合规页照常写入正式段卷。</p>
    <div class="policy-inline" v-if="policy">
      <span class="policy-chip small">{{ policy.path_label || policy.path }}</span>
      <span class="muted">魔数闸独立于 CRC 严检开关，关闭严检也不会放行撕裂魔数页</span>
    </div>
    <div class="form-row">
      <label>源名<input v-model="sourceName" placeholder="如 WS-TMG-01 / seg-demo-a"/></label>
      <label class="check-label">严检 CRC<input type="checkbox" v-model="strictCrc"/></label>
      <label>段文件<input type="file" ref="file"/></label>
      <button class="btn" :disabled="busy" @click="submit">{{ busy ? "投喂记账中…" : "开始投喂" }}</button>
    </div>
    <p :class="msgClass()" class="ingest-message">{{ message }}</p>
    <div v-if="lastJob" class="last-job-card">
      <div class="muted">最近作业 {{ lastJob.job_key }} · 状态 {{ lastJob.state }}</div>
      <div class="account-grid">
        <span>合规入正式卷：<strong class="tag-ok">{{ lastJob.formal_pages_added ?? lastJob.good_pages }}</strong> 页</span>
        <span>坏页拒收：<strong class="tag-bad">{{ lastJob.bad_pages }}</strong> 页</span>
        <span>魔数撕裂隔离：<strong class="tag-bad">{{ lastJob.torn_magic_pages ?? 0 }}</strong> 页</span>
        <span>隔离廊新增：<strong class="tag-warn">{{ lastJob.quarantine_pages_added ?? lastJob.bad_pages }}</strong> 行</span>
      </div>
    </div>
    <ul class="muted" style="margin-top:10px;padding-left:18px">
      <li>段文件须为 512 字节整数倍，否则上传直接被拒。</li>
      <li>魔数四字节任一不符即判 TORN_MAGIC：该页不进正式段卷，整页 hex 与实际魔数持久化到隔离廊。</li>
      <li>同批其余完备合规页照常入账，正式卷净页数只按好页递增，双卷分账可交叉核对。</li>
      <li>配额按合规好页递增；并发同页上传由库级锁与单事务记账收敛，不会双增正式净页。</li>
    </ul>
  </section>`
};
