window.WalsegSegmentDeck = {
  name: "WalsegSegmentDeck",
  props: {
    volumes: Array,
    segments: Array,
    selectedVol: String,
    board: Object,
    policy: Object,
  },
  emits: ["select-vol"],
  methods: {
    fmtNum(v) { return (v === null || v === undefined) ? "—" : String(v); },
    statusClass(s) {
      if (s.formal_status === "formal" && !(s.torn_magic_count > 0)) return "tag-ok";
      return "tag-bad";
    },
    statusText(s) {
      if (s.formal_status === "formal") return "formal · 全齐套";
      if (s.torn_magic_count > 0) return "mixed · 撕裂已分账";
      return "mixed · 含拒收";
    },
    formalCount(s) {
      return s.formal_page_count ?? (s.formal_status === "formal" ? s.page_count : 0);
    },
    quarantineCount(s) {
      return s.quarantine_page_count ?? (s.formal_status !== "formal" ? s.page_count : 0);
    },
  },
  template: `
  <section class="panel">
    <h2>段卷与段文件（正式卷 / 隔离廊双卷分账）</h2>
    <p class="muted">512 字节页为最小寻址单位；walseg-01 口径下魔数撕裂页不计正式净页，只进隔离廊留证。</p>
    <div class="form-row">
      <label>段卷
        <select :value="selectedVol" @change="$emit('select-vol', $event.target.value)">
          <option v-for="v in volumes" :key="v.vol_key" :value="v.vol_key">{{ v.vol_key }} · 分片 {{ v.shard_id }}</option>
        </select>
      </label>
      <div v-if="board" class="board-kv">
        <span>正式净页 <strong class="tag-ok">{{ board.used_pages }}</strong> / 配额 {{ board.quota_pages }}</span>
        <span>隔离廊证据 <strong class="tag-bad">{{ board.quarantine_rows }}</strong> 行（其中 TORN_MAGIC {{ board.torn_magic_quarantine_rows || 0 }}）</span>
        <span>段台账撕裂页 <strong class="tag-bad">{{ board.torn_magic_pages_ledger || 0 }}</strong></span>
      </div>
    </div>
    <div class="policy-inline" v-if="policy">
      <span class="policy-chip small">{{ policy.path_label || policy.path }}</span>
      <span class="muted">{{ policy.title }}</span>
    </div>
    <table v-if="segments.length" class="seg-table">
      <thead><tr>
        <th>段号</th><th>epoch</th><th>批次总页</th><th>正式页</th><th>隔离页</th><th>魔数撕裂</th><th>账实状态</th><th>路径标签</th>
      </tr></thead>
      <tbody>
        <tr v-for="s in segments" :key="s.id || (s.seg_no + s.path_label)" :class="{ 'row-torn': s.torn_magic_count > 0 }">
          <td>{{ s.seg_no }}</td>
          <td>{{ s.epoch }}</td>
          <td>{{ s.page_count }}</td>
          <td class="tag-ok">{{ fmtNum(formalCount(s)) }}</td>
          <td :class="quarantineCount(s) ? 'tag-bad' : 'muted'">{{ fmtNum(quarantineCount(s)) }}</td>
          <td :class="s.torn_magic_count ? 'tag-bad' : 'muted'">{{ s.torn_magic_count || 0 }}</td>
          <td><span :class="statusClass(s)">{{ statusText(s) }}</span></td>
          <td class="path-cell">{{ s.path_label }}</td>
        </tr>
      </tbody>
    </table>
    <p v-else class="muted">该卷尚无段文件，请先投喂字节。</p>
    <p class="muted">页宽固定 512 字节；「正式页」合计应等于段卷净页数 used_pages 的增量，「隔离页」与隔离廊行数可交叉核对。</p>
    <p class="muted">混收段 formal_status 为 mixed 时，看板须与隔离廊条目数交叉核对；魔数撕裂行绝不显示为正式记录。</p>
  </section>`
};
