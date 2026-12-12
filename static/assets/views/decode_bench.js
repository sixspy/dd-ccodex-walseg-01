window.WalsegDecodeBench = {
  name: "WalsegDecodeBench",
  props: { faults: Array, policy: Object },
  data() {
    return { report: null, busy: false, error: "" };
  },
  computed: {
    pages() { return (this.report && this.report.pages) || []; },
    summary() {
      return (this.report && this.report.summary) || null;
    },
    replay() { return (this.report && this.report.replay) || null; },
    tornFault() {
      return (this.faults || []).find((f) => f.slug === "torn_magic") || null;
    },
    overallClass() {
      if (!this.summary) return "muted";
      return this.summary.all_lamps_green ? "lamp-green-text" : "lamp-red-text";
    },
  },
  methods: {
    async preview() {
      const file = this.$refs.sample.files[0];
      if (!file) { this.error = "请选择样本页文件（如 fixtures/pages/page_torn_magic.bin）"; return; }
      const fd = new FormData();
      fd.append("file", file);
      this.busy = true;
      this.error = "";
      try {
        const res = await fetch("/api/decode/preview", { method: "POST", body: fd, credentials: "include" });
        const data = await res.json();
        if (!data.ok) { this.error = data.message || "扫页失败"; this.report = null; return; }
        this.report = data;
      } catch (err) {
        this.error = "解码台请求失败：" + err;
        this.report = null;
      } finally {
        this.busy = false;
      }
    },
    magicPairs(magic) {
      if (!magic || !magic.actual_hex) return "";
      return (magic.actual_hex.match(/.{2}/g) || []).join(" ");
    },
    expectedPairs(magic) {
      if (!magic || !magic.expected_hex) return "57 53 45 47";
      return (magic.expected_hex.match(/.{2}/g) || []).join(" ");
    },
    faultCardClass(f) {
      return f.slug === "torn_magic" && f.wired ? "fault-card fault-card-wired" : "fault-card";
    },
  },
  template: `
  <section class="panel">
    <h2>解码预览与页型故障表</h2>
    <div class="policy-banner" v-if="policy">
      <span class="policy-dot"></span>
      <div>
        <strong>walseg-01 定调（{{ policy.path_label || policy.path }}）</strong>
        <div class="muted">{{ policy.title }}</div>
        <code class="policy-id">{{ policy.policy_id }}</code>
      </div>
    </div>
    <div class="form-row">
      <label>样本页文件
        <input type="file" ref="sample"/>
      </label>
      <button class="btn" :disabled="busy" @click="preview">{{ busy ? "扫页中…" : "扫页预览" }}</button>
      <span class="muted">只读不上账；页灯与投喂/段卷共用同一魔数口径</span>
    </div>
    <p class="tag-bad" v-if="error">{{ error }}</p>

    <div v-if="summary" class="decode-summary" :class="overallClass">
      <span class="lamp" :class="summary.all_lamps_green ? 'lamp-green' : 'lamp-red'"></span>
      <strong>{{ summary.all_lamps_green ? "全部页型齐套 · 可升格" : "检出残缺页头魔数/畸形页 · 终局禁止升格" }}</strong>
      <span class="muted">
        总页 {{ summary.page_count }} · 齐套 {{ summary.accepted_pages }} ·
        拒收 {{ summary.rejected_pages }} · 魔数撕裂 {{ summary.torn_magic_pages }}
      </span>
    </div>

    <div class="grid-two">
      <div>
        <h3 class="muted">扫页结果（页型状态灯）</h3>
        <div v-if="!pages.length" class="muted">尚未扫页。选择 WS-TMG-01 样本（page_torn_magic.bin）后点「扫页预览」。</div>
        <div v-for="p in pages" :key="p.index" class="page-lamp-row" :class="'row-' + p.lamp">
          <div class="page-lamp-head">
            <span class="lamp" :class="'lamp-' + p.lamp" :title="p.promotable ? '可升格' : '不可升格'"></span>
            <span :class="p.ok ? 'tag-ok' : 'tag-bad'">#{{ p.index }}</span>
            <span class="lamp-text" :class="p.promotable ? 'tag-ok' : 'tag-bad'">{{ p.lamp_text }}</span>
          </div>
          <div v-if="p.ok" class="muted">
            LSN {{ p.lsn }} · epoch {{ p.epoch }} · 页型 0x{{ (p.page_type || 0).toString(16) }} · 记录 {{ p.records.length }} · CRC {{ p.crc_ok ? "OK" : "BAD" }}
          </div>
          <div v-else class="page-error-detail">
            <span class="tag-bad">{{ p.error_code }}</span>
            <span v-if="p.torn_magic" class="torn-detail">
              魔数期望 <code>{{ expectedPairs(p.magic) }}</code> / 实际 <code>{{ magicPairs(p.magic) }}</code>
              （残缺 {{ p.magic && p.magic.torn_bytes }} 字节）→ 禁升格，投喂时精准剥离入隔离廊
            </span>
          </div>
        </div>

        <div v-if="replay" class="replay-chain">
          <h3 class="muted">回放链（撕裂页不进链，防止带偏整条日志）</h3>
          <div class="chain-chips">
            <span v-for="c in replay.chain" :key="'c' + c.index" class="chain-chip chain-ok">
              P{{ c.index }} · LSN {{ c.lsn }}
            </span>
            <span v-for="e in replay.excluded" :key="'e' + e.index" class="chain-chip chain-bad">
              P{{ e.index }} 排除 · {{ e.error_code }}<template v-if="e.torn_magic"> · 魔数撕裂</template>
            </span>
            <span v-if="!replay.chain.length && !replay.excluded.length" class="muted">空样本</span>
          </div>
          <p class="muted">链长 {{ replay.chain_length }} · 排除 {{ replay.excluded_count }} · LSN 单调 {{ replay.lsn_monotonic ? "是" : "否" }}</p>
        </div>
      </div>

      <div>
        <h3 class="muted">登记故障（十五切口）</h3>
        <div class="fault-grid">
          <div v-for="f in faults" :key="f.slug" :class="faultCardClass(f)">
            <strong>{{ f.cut_id }}. {{ f.title }}</strong><br/>
            <span class="muted">页型 0x{{ f.page_type.toString(16) }} ·
              <span :class="f.wired ? 'tag-ok' : 'tag-bad'">{{ f.wired ? "已接线" : "空桩" }}</span>
            </span>
            <div v-if="f.slug === 'torn_magic' && f.wired" class="wired-note">
              walseg-01 乙口径：魔数校验面 / 段卷列表 / 解码页型灯三面同源
            </div>
            <div v-else class="muted">{{ f.symptom }}</div>
          </div>
        </div>
      </div>
    </div>
    <p class="muted">扫页预览不上账，仅供值班对照 TLV 偏移与错误码；正式账以「投喂」作业的段卷净页与隔离廊分册为准。</p>
  </section>`
};
