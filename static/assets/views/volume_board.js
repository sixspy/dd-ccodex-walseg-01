window.WalsegVolumeBoard = {
  name: "WalsegVolumeBoard",
  props: { cards: Array },
  methods: {
    quotaLabel(card) {
      if (window.WalsegFormat && window.WalsegFormat.formatQuota) {
        return window.WalsegFormat.formatQuota(card.used_pages, card.quota_pages);
      }
      return card.used_pages + "/" + card.quota_pages;
    },
    stateClass(card) {
      const ratio = card.quota_pages ? card.used_pages / card.quota_pages : 0;
      if (ratio >= 1) return "tag-bad";
      if (ratio >= 0.85) return "tag-warn";
      return "tag-ok";
    },
  },
  template: `
  <section class="panel">
    <h2>段卷配额与双卷账实看板</h2>
    <div class="fault-grid board-grid">
      <div v-for="c in cards" :key="c.vol_key" class="fault-card board-card">
        <strong>{{ c.vol_key }}</strong>
        <div class="muted">分片 {{ c.shard_id }} · {{ c.status }} · {{ c.note }}</div>
        <div :class="stateClass(c)" class="quota-line">{{ quotaLabel(c) }}（正式净页/配额）</div>
        <div class="board-accounts">
          <span>段文件 {{ c.segment_count }}</span>
          <span>正式台账页 {{ c.formal_page_estimate }}</span>
          <span class="tag-bad">隔离廊 {{ c.quarantine_rows }} 行</span>
          <span class="tag-bad" v-if="c.torn_magic_quarantine_rows">TORN_MAGIC {{ c.torn_magic_quarantine_rows }}</span>
        </div>
      </div>
    </div>
  </section>`
};
