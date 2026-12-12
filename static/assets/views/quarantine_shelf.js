window.WalsegQuarantineShelf = {
  name: "WalsegQuarantineShelf",
  props: { items: Array, volKey: String },
  methods: {
    fmtHex(row) {
      if (window.WalsegFormat && window.WalsegFormat.shortenHex) {
        return window.WalsegFormat.shortenHex(row.raw_hex, 12);
      }
      return (row.raw_hex || "").slice(0, 24);
    },
    magicPairs(row) {
      const h = row.magic_actual || "";
      if (!h) return "";
      return (h.match(/.{2}/g) || []).join(" ");
    },
    isTorn(row) {
      return row.error_code === "TORN_MAGIC";
    },
  },
  template: `
  <section class="panel quarantine-panel">
    <h2>隔离廊 · {{ volKey }}
      <span class="shelf-count" :class="items.length ? 'tag-bad' : 'muted'">{{ items.length }} 条留证</span>
    </h2>
    <p class="muted">畸形定长页精准剥离后单独持久化：错误码、整页十六进制、实际魔数与策略版本齐全；隔离廊与正式段卷分账，任何隔离页都不计正式净页。</p>
    <table v-if="items.length" class="quarantine-table">
      <thead><tr><th>页序</th><th>错误码</th><th>实际魔数</th><th>策略口径</th><th>时间</th><th>原始页片段</th></tr></thead>
      <tbody>
        <tr v-for="row in items" :key="row.id" :class="{ 'row-torn': isTorn(row) }">
          <td>{{ row.page_index }}</td>
          <td><span class="tag-bad">{{ row.error_code }}</span></td>
          <td><code v-if="row.magic_actual" class="magic-actual">{{ magicPairs(row) }}</code><span v-else class="muted">—</span></td>
          <td><code v-if="row.policy_id" class="policy-id">{{ row.policy_id }}</code><span v-else class="muted">旧基线样本</span></td>
          <td class="muted">{{ row.created_at }}</td>
          <td><code>{{ fmtHex(row) }}</code></td>
        </tr>
      </tbody>
    </table>
    <p v-else class="muted">当前卷隔离廊为空：投喂含撕裂魔数页的 WS-TMG-01 批次后，这里必须出现 TORN_MAGIC 留证行。</p>
  </section>`
};
