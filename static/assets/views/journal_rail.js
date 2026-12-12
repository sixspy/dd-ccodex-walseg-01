window.WalsegJournalRail = {
  name: "WalsegJournalRail",
  props: { entries: Array },
  methods: {
    actionClass(action) {
      if (action === "torn_magic_quarantine") return "tag-bad";
      if (action === "ingest") return "tag-ok";
      if (action === "seed_segment") return "tag-warn";
      return "muted";
    },
  },
  template: `
  <section class="panel">
    <h2>回放日志册</h2>
    <p class="muted">检查点、投喂与段切换动作按时间落账；walseg-01 起魔数撕裂剥离单独记 torn_magic_quarantine 审计行。</p>
    <table v-if="entries.length" class="journal-table">
      <thead><tr><th>时间</th><th>卷</th><th>段</th><th>LSN</th><th>动作</th><th>摘要</th></tr></thead>
      <tbody>
        <tr v-for="e in entries" :key="e.id" :class="{ 'row-torn': e.action === 'torn_magic_quarantine' }">
          <td class="muted">{{ e.created_at }}</td>
          <td>{{ e.volume_id }}</td>
          <td>{{ e.seg_no }}</td>
          <td>{{ e.lsn }}</td>
          <td><span :class="actionClass(e.action)">{{ e.action }}</span></td>
          <td class="detail-cell">{{ e.detail }}</td>
        </tr>
      </tbody>
    </table>
    <p v-else class="muted">暂无日志。</p>
    <p class="muted">seed_segment 行来自 fixtures 冷启动；ingest 行摘要含 good/total 页比；torn_magic_quarantine 行记录撕裂页数与乙路径策略版本。</p>
    <p class="muted">回放前须核对 LSN 单调性；魔数残缺页已在解码/投喂面排除，不会把垃圾头 LSN 带进回放链。</p>
  </section>`
};
