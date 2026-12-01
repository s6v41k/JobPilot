/* Map tab: the vacancies on a map of Belgium (Leaflet, stored in web/vendor/leaflet).
 * No LLM involved. The pins come from the data on this computer (/api/map): no live call, no Adzuna call.
 * The map background (OpenStreetMap tiles) needs internet; the pins and the popups work without it.
 */
JPUI.MapTab = {
  props: { active: Boolean },
  emits: ["notify"],
  data() {
    return {
      f: { keywords: "", job_type: "", region: "", city: "", language: "" },
      result: null, loading: false, searched: false,
      noLibrary: false,           // Leaflet could not be loaded
      tilesFailed: false,         // the map background could not be loaded (offline)
    };
  },
  computed: {
    summary() {
      if (!this.result) return "";
      const r = this.result;
      const hidden = r.without_position ? ", " + r.without_position + " without a position" : "";
      return r.points.length + " on the map" + hidden;
    },
  },
  watch: {
    active(now) { if (now) this.show(); },
  },
  mounted() {
    if (this.active) this.show();
  },
  beforeUnmount() {
    if (this.map) { this.map.remove(); this.map = null; }
  },
  methods: {
    show() {
      // The tab is hidden with v-show, so the map must be told its size again every time it is shown.
      this.$nextTick(() => {
        this.ensureMap();
        if (this.map) this.map.invalidateSize();
        if (!this.searched) this.load();
      });
    },
    ensureMap() {
      if (this.map || this.noLibrary) return;
      if (!window.L || !L.markerClusterGroup) { this.noLibrary = true; return; }
      this.map = L.map(this.$refs.map, { center: [50.6, 4.6], zoom: 8, minZoom: 6, maxZoom: 17 });
      const tiles = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      });
      tiles.on("tileerror", () => { this.tilesFailed = true; });
      tiles.on("tileload", () => { this.tilesFailed = false; });
      tiles.addTo(this.map);
      this.group = L.markerClusterGroup({ showCoverageOnHover: false, maxClusterRadius: 45 });
      this.map.addLayer(this.group);
    },
    popup(p) {
      const esc = JP.escapeHtml;
      const where = [p.company, p.city].filter(Boolean).map(esc).join(" · ");
      const safe = typeof p.url === "string" && /^https?:\/\//i.test(p.url);
      return "<b>" + esc(p.title) + "</b><br>" + where + (p.job_type ? "<br><i>" + esc(p.job_type) + "</i>" : "")
        + (safe ? '<br><a href="' + esc(p.url) + '" target="_blank" rel="noopener noreferrer">Open ad</a>' : "");
    },
    draw(points) {
      if (!this.group) return;
      this.map.invalidateSize();
      this.group.clearLayers();
      const markers = points.map((p) => L.circleMarker([p.lat, p.lon], {
        radius: 7, color: "#1a1500", weight: 1, fillColor: "#f5c518", fillOpacity: 0.9,
      }).bindPopup(this.popup(p)));
      this.group.addLayers(markers);
      if (markers.length) this.map.fitBounds(this.group.getBounds().pad(0.1), { maxZoom: 11 });
    },
    async load() {
      this.searched = true;
      this.loading = true;
      const params = new URLSearchParams();
      Object.entries(this.f).forEach(([k, v]) => { if (v) params.set(k, v); });
      try {
        this.result = await JPUI.api("/api/map?" + params.toString());
        this.draw(this.result.points);
      } catch (e) {
        this.$emit("notify", "error", "Could not load the map: " + e.message);
      } finally {
        this.loading = false;
      }
    },
    reset() {
      this.f = { keywords: "", job_type: "", region: "", city: "", language: "" };
      this.load();
    },
  },
  template: `
    <section class="page tabpage maptab">
      <div class="col wide">
        <form class="filters" @submit.prevent="load">
          <input class="grow" v-model.trim="f.keywords" maxlength="100" placeholder="Keywords, e.g. barista, developer" aria-label="Keywords">
          <select v-model="f.job_type" aria-label="Type of work">
            <option value="">Any type</option><option value="student">Student job</option><option value="part-time">Part-time</option>
            <option value="internship">Internship</option><option value="full-time">Full-time</option>
          </select>
          <select v-model="f.region" aria-label="Region">
            <option value="">All regions</option><option value="flanders">Flanders</option>
            <option value="wallonia">Wallonia</option><option value="brussels">Brussels</option>
          </select>
          <input v-model.trim="f.city" maxlength="60" placeholder="City" aria-label="City">
          <button class="btn primary" :disabled="loading">Show on map</button>
          <button type="button" class="btn" @click="reset" :disabled="loading">Reset</button>
        </form>

        <div class="resultbar" v-if="result && !loading">
          <b>{{ summary }}</b>
          <span v-for="s in result.sources" :key="s">Data: {{ s }}</span>
          <span>Click a pin for the vacancy; numbers are groups of vacancies close together (click to zoom in).</span>
        </div>
        <div class="banner warn" v-if="tilesFailed"><span>The map background needs internet and could not be loaded. The pins still work.</span></div>
        <div class="banner warn" v-if="noLibrary"><span>The map library could not be loaded. Use the Jobs tab instead.</span></div>
        <div class="loading" v-if="loading"><span class="dots"><span></span><span></span><span></span></span> Loading the map...</div>
        <p class="hint" v-if="result && !loading && !result.points.length">
          No vacancy with a position matches. Try fewer words or another region (Flanders is only partly covered by the free data).
        </p>

        <div class="mapbox" ref="map" aria-label="Map of vacancies in Belgium"></div>
      </div>
    </section>`,
};
