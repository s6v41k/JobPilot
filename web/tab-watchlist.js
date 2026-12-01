/* Watchlist panel (inside the Jobs tab): save a search, then ask for NEW vacancies only.
 * No LLM involved. A check only reads the free Le Forem copy on this computer (it never spends Adzuna calls).
 */
JPUI.WatchPanel = {
  props: { filters: Object, saved: Object },
  emits: ["notify", "save"],
  components: { "job-card": JPUI.JobCard },
  data() { return { searches: [], loaded: false, busy: false, found: null }; },
  computed: {
    hasFilter() { return Object.entries(this.filters).some(([k, v]) => ["keywords", "job_type", "region", "city", "language"].includes(k) && v); },
  },
  mounted() { this.load(); },
  methods: {
    describe(s) {
      const p = s.params;
      return [p.keywords, p.job_type, p.city, p.region, p.language && p.language.toUpperCase()].filter(Boolean).join(", ") || "all vacancies";
    },
    async load() {
      try {
        this.searches = (await JPUI.api("/api/searches")).searches;
        this.loaded = true;
      } catch (e) {
        this.$emit("notify", "error", "Could not load the saved searches: " + e.message);
      }
    },
    async saveCurrent() {
      this.busy = true;
      const body = {};
      ["keywords", "job_type", "region", "city", "language"].forEach((k) => { if (this.filters[k]) body[k] = this.filters[k]; });
      try {
        const res = await JPUI.api("/api/searches", { method: "POST", ...JPUI.jsonBody(body) });
        this.$emit("notify", "info", res.already_saved ? "This search was already saved."
          : "Search saved. Press Check later to see only the vacancies that are new.");
        await this.load();
      } catch (e) {
        this.$emit("notify", "error", "Could not save the search: " + e.message);
      } finally {
        this.busy = false;
      }
    },
    async check(id) {
      this.busy = true;
      this.found = null;
      try {
        this.found = await JPUI.api("/api/searches/check" + (id ? "?search_id=" + id : ""), { method: "POST" });
        await this.load();
      } catch (e) {
        this.$emit("notify", "error", "Check failed: " + e.message);
      } finally {
        this.busy = false;
      }
    },
    async remove(s) {
      try {
        await JPUI.api("/api/searches/" + s.id, { method: "DELETE" });
        this.found = null;
        await this.load();
      } catch (e) {
        this.$emit("notify", "error", "Could not delete: " + e.message);
      }
    },
    when: JP.shortDate,
  },
  template: `
    <details class="watch panel">
      <summary>Watchlist <span class="meta">- {{ searches.length }} saved {{ searches.length === 1 ? 'search' : 'searches' }}</span></summary>
      <p class="hint">Save a search, then press Check (or ask the chat "anything new?") to see only vacancies that are <b>new</b> since the last check. Checks use the free local copy of the
        Le Forem list (refresh it in the Profile tab first to get the newest offers).</p>
      <div class="row">
        <button class="btn primary" :disabled="busy || !hasFilter" @click="saveCurrent"
                :title="hasFilter ? 'Save the filters above' : 'Fill in at least one filter above first'">Watch this search</button>
        <button class="btn" :disabled="busy || !searches.length" @click="check()">Check all for new vacancies</button>
        <span class="meta" v-if="busy">Working...</span>
      </div>
      <ul class="saved-searches" v-if="searches.length">
        <li v-for="s in searches" :key="s.id">
          <span><b>{{ describe(s) }}</b> <span class="meta">- {{ s.seen }} known vacancies, last checked {{ when(s.last_checked_at) }}</span></span>
          <span class="row">
            <button class="btn" :disabled="busy" @click="check(s.id)">Check</button>
            <button class="btn" :disabled="busy" @click="remove(s)" title="Stop watching this search">Delete</button>
          </span>
        </li>
      </ul>
      <p class="hint" v-else-if="loaded">Nothing saved yet.</p>

      <div v-if="found">
        <p><b>{{ found.count }}</b> new {{ found.count === 1 ? 'vacancy' : 'vacancies' }}
          <span class="meta" v-for="s in found.searches" :key="s.id">· {{ s.name }}: {{ s.new }} new of {{ s.looked_at }} looked at</span></p>
        <div class="cards" v-if="found.jobs.length">
          <job-card v-for="j in found.jobs" :key="j.id" :job="j" :saved="saved.has(j.id)" @save="$emit('save', j)"></job-card>
        </div>
        <p class="hint" v-else>Nothing new since the last check.</p>
      </div>
    </details>`,
};
