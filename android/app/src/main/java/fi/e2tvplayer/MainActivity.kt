// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 E2TVPlayer contributors
package fi.e2tvplayer

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.Html
import android.text.InputType
import android.view.KeyEvent
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.TextView
import androidx.recyclerview.widget.LinearLayoutManager
import androidx.recyclerview.widget.RecyclerView
import org.json.JSONArray
import org.json.JSONObject
import java.util.Calendar

/** A row in the list: recording, folder, bouquet, channel, music folder or track. */
class Row(
    val type: String,             // up, dir, movie, bouquet, service, mup, mdir, track, station, r* (radio menus)
    val title: String,
    val sub: String = "",
    val right: String = "",
    val right2: String = "",
    val icon: String = "",
    val progress: Float = 0f,
    val meta: String = "",
    val desc: String = "",
    val path: String = "",
    val ref: String = "",
    val length: Long = 0,
    val movie: JSONObject? = null,
    val file: JSONObject? = null     // music: an audio file of the box's listing
)

class MainActivity : Activity() {

    private lateinit var list: RecyclerView
    private lateinit var adapter: RowAdapter
    private lateinit var tabRec: TextView
    private lateinit var tabCh: TextView
    private lateinit var tabEpg: TextView
    private lateinit var tabMusic: TextView
    private lateinit var tabRadio: TextView
    private lateinit var dCover: android.widget.ImageView
    private lateinit var epg: EpgGridView
    private lateinit var content: View
    private lateinit var tabSort: TextView
    private lateinit var tabSet: TextView
    private lateinit var crumb: TextView
    private lateinit var nowbar: TextView
    private lateinit var clock: TextView
    private lateinit var empty: TextView
    private lateinit var busy: ProgressBar
    private lateinit var dTitle: TextView
    private lateinit var dMeta: TextView
    private lateinit var dDesc: TextView
    private lateinit var footer: TextView
    private val ui = Handler(Looper.getMainLooper())

    private var mode = "movies"                 // movies, channels, epg, music, radio
    private var epgBouquet: JSONObject? = null
    private var epgServices: List<JSONObject> = emptyList()
    private val epgQueue = ArrayList<String>()
    private var epgActive = 0
    /** timers on the box: service reference (10 fields), begin, end, event id */
    private data class Timer(val ref: String, val begin: Long, val end: Long, val eit: Long)
    private var timers: List<Timer> = emptyList()
    private var root: String? = null
    private var dir: String? = null
    private var movieData: JSONObject? = null
    private val remember = HashMap<String, Int>()
    private var bouquets: List<JSONObject> = emptyList()
    private var bouquet: JSONObject? = null
    private var services: List<JSONObject> = emptyList()
    private var now = HashMap<String, JSONObject>()
    private var bouquetIndex = 0
    private var loadGen = 0
    /** music: the listing of the folder open (path "" = the drives) */
    private var musicData: JSONObject? = null
    private val musicRemember = HashMap<String, Int>()
    /** radio: the first page from the box (favourites, recent, region) and the pages opened from it */
    private var radioHome: JSONObject? = null
    private val radioStack = ArrayList<RadioLevel>()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Box.init(this)
        setContentView(R.layout.activity_main)
        list = findViewById(R.id.list)
        tabRec = findViewById(R.id.tabRec)
        tabCh = findViewById(R.id.tabCh)
        tabEpg = findViewById(R.id.tabEpg)
        tabMusic = findViewById(R.id.tabMusic)
        tabRadio = findViewById(R.id.tabRadio)
        dCover = findViewById(R.id.dCover)
        epg = findViewById(R.id.epg)
        content = findViewById(R.id.content)
        tabSort = findViewById(R.id.tabSort)
        tabSet = findViewById(R.id.tabSet)
        crumb = findViewById(R.id.crumb)
        nowbar = findViewById(R.id.nowbar)
        clock = findViewById(R.id.clock)
        empty = findViewById(R.id.empty)
        busy = findViewById(R.id.busy)
        dTitle = findViewById(R.id.dTitle)
        dMeta = findViewById(R.id.dMeta)
        dDesc = findViewById(R.id.dDesc)
        footer = findViewById(R.id.footer)
        tabRec.text = T("Recordings")
        tabCh.text = T("Channels")
        tabEpg.text = T("Guide")
        tabMusic.text = T("Music")
        tabRadio.text = T("Radio")
        tabSet.text = T("Settings")
        langCur = I18n.cur()
        Box.hello(BuildConfigCompat.version(this))
        if (!Update.onStatus(this, intent)) Update.check(this)
        findViewById<TextView>(R.id.title).text =
            Html.fromHtml("E2<font color='#4FA3FF'>TV</font>Player")

        adapter = RowAdapter()
        list.layoutManager = LinearLayoutManager(this)
        list.adapter = adapter
        list.itemAnimator = null

        tabRec.setOnClickListener { showMovies() }
        tabCh.setOnClickListener { showChannels() }
        tabEpg.setOnClickListener { showEpg() }
        tabMusic.setOnClickListener { showMusic() }
        tabRadio.setOnClickListener { showRadio() }
        epg.needEvents = { ref -> queueEpg(ref) }
        epg.onWatch = { row -> watchFromEpg(row) }
        epg.onInfo = { row, ev -> epgInfo(row, ev) }
        epg.hasTimer = { ref, ev -> timerOf(ref, ev) != null }
        tabSort.setOnClickListener { toggleSort() }
        tabSet.setOnClickListener { settings() }
        updateTabs()
        tick()

        if (Box.host.isEmpty()) {
            findBox(first = true)
        } else {
            showStart()
        }
    }

    private val ticker = object : Runnable {
        override fun run() { tick(); ui.postDelayed(this, 30000) }
    }

    private var langCur = ""

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        Update.onStatus(this, intent)
    }

    override fun onResume() {
        super.onResume()
        if (I18n.cur() != langCur) { recreate(); return }
        Shots.resumed(this)
        ui.removeCallbacks(ticker)
        ui.postDelayed(ticker, 30000)
        if (Box.host.isNotEmpty()) refreshStatus()
        // after playback, refresh the progress bars
        if (mode == "movies" && movieData != null) renderMovies(currentIndex())
        MusicActivity.lastPath?.let { p -> if (mode == "music") adapter.rows.indexOfFirst { it.path == p }.takeIf { it >= 0 }?.let { renderMusic(it) } }
        MusicActivity.lastStation?.let { p -> if (mode == "radio") refreshRadio(p) }
        MusicActivity.lastStation = null
        MusicActivity.lastPath = null
        if (mode == "epg") {
            PlayerActivity.lastRef?.let { epg.selectRef(it) }
            epg.invalidate()
        }
        PlayerActivity.lastRef = null
    }

    override fun onDestroy() {
        super.onDestroy()
        Shots.destroyed(this)
    }

    override fun onPause() {
        super.onPause()
        ui.removeCallbacks(ticker)
    }

    private fun tick() {
        val c = Calendar.getInstance()
        clock.text = String.format("%02d:%02d", c.get(Calendar.HOUR_OF_DAY), c.get(Calendar.MINUTE))
        if (Box.host.isNotEmpty()) refreshStatus()
    }

    private var boxName = ""
    private var boxNameHost = ""

    private fun refreshStatus() {
        if (boxNameHost != Box.host) {
            boxNameHost = Box.host
            boxName = ""
            Box.get("/api/deviceinfo", timeoutMs = 8000, ok = { d ->
                val n = (d.optString("brand") + " " + d.optString("model").ifEmpty { d.optString("boxtype") }).trim()
                if (n.isNotEmpty() && n != boxName) { boxName = n; refreshStatus() }
            }, fail = { })
        }
        Box.get("/api/statusinfo", timeoutMs = 8000, ok = { s ->
            val parts = ArrayList<String>()
            val standby = s.optString("inStandby") == "true" || s.optBoolean("inStandby", false)
            if (standby) parts.add(T("in standby")) else {
                s.optString("currservice_station").takeIf { it.isNotEmpty() }?.let { parts.add(it) }
                s.optString("currservice_name").takeIf { it.isNotEmpty() }?.let { parts.add(it) }
            }
            val rec = s.optString("isRecording") == "true" || s.optBoolean("isRecording", false)
            val html = (if (rec) T("<font color='#FF5A5A'><b>● RECORDING</b></font> &nbsp; ") else "") +
                Html.escapeHtml(if (boxName.isNotEmpty()) "$boxName " else T("Box ")) + Html.escapeHtml(Box.host) + (if (parts.isEmpty()) "" else " · " + Html.escapeHtml(parts.joinToString(" — ")))
            nowbar.text = Html.fromHtml(html)
        }, fail = { err -> nowbar.text = Html.fromHtml(T("<font color='#FF5A5A'>No connection to the box</font> · ") + Html.escapeHtml(err)) })
    }

    private fun updateTabs() {
        tabRec.isSelected = mode == "movies"
        tabCh.isSelected = mode == "channels"
        tabEpg.isSelected = mode == "epg"
        tabMusic.isSelected = mode == "music"
        tabRadio.isSelected = mode == "radio"
        epg.visibility = if (mode == "epg") View.VISIBLE else View.GONE
        content.visibility = if (mode == "epg") View.GONE else View.VISIBLE
        tabSort.visibility = if (mode == "movies") View.VISIBLE else View.GONE
        tabSort.text = if (sortByName()) T("A–Z") else T("Newest first")
        footer.text = when (mode) {
            "movies" -> T("OK play   ·   long OK: menu (delete, from start)   ·   ▲ up to tabs   ·   BACK parent folder")
            "epg" -> T("OK watch / info   ·   red: timer   ·   ◀▶ programme   ·   ▲▼ channel   ·   ◀◀▶▶ ±2 h   ·   BACK channels")
            "music" -> T("OK play   ·   ▲ up to tabs   ·   BACK parent folder")
            "radio" -> T("OK play   ·   green or long OK: favourite   ·   ▲ up to tabs   ·   BACK back")
            else -> T("OK watch   ·   ▲ up to tabs   ·   BACK back")
        }
    }

    private fun setBusy(on: Boolean) { busy.visibility = if (on) View.VISIBLE else View.GONE }

    private fun setRows(rows: List<Row>, index: Int, emptyText: String, focus: Boolean = true) {
        adapter.rows = rows
        adapter.notifyDataSetChanged()
        empty.text = emptyText
        empty.visibility = if (rows.isEmpty()) View.VISIBLE else View.GONE
        val i = index.coerceIn(0, maxOf(0, rows.size - 1))
        (list.layoutManager as LinearLayoutManager).scrollToPositionWithOffset(i, list.height / 3)
        details(rows.getOrNull(i))
        if (focus && rows.isNotEmpty()) {
            list.post {
                list.findViewHolderForAdapterPosition(i)?.itemView?.requestFocus()
                    ?: list.post { list.findViewHolderForAdapterPosition(i)?.itemView?.requestFocus() }
            }
        } else if (rows.isEmpty()) {
            activeTab().requestFocus()
        }
    }

    private fun activeTab(): TextView = when (mode) { "movies" -> tabRec; "music" -> tabMusic; "radio" -> tabRadio; "epg" -> tabEpg; else -> tabCh }

    private fun currentIndex(): Int {
        val f = list.focusedChild ?: return 0
        val p = list.getChildAdapterPosition(f)
        return if (p == RecyclerView.NO_POSITION) 0 else p
    }

    private fun details(r: Row?) {
        dTitle.text = r?.title ?: ""
        dMeta.text = if (r?.meta.isNullOrEmpty()) "" else Html.fromHtml(r!!.meta)
        dDesc.text = r?.desc ?: ""
        if (r != null && (r.type == "track" || (r.type == "mdir" && r.sub == T("Folder")))) {
            Covers.load(r.path, dCover, 440)
        } else if (r != null && r.type == "station" && r.file?.optBoolean("logo") == true) {
            Covers.loadUrl(Covers.logoUrl(r.path), dCover, 440)
        } else {
            dCover.tag = null
            dCover.visibility = View.GONE
        }
    }

    // ---------------------------------------------------------------- recordings

    private fun sortByName() = Box.prefs.getString("sort", "date") == "name"

    private fun toggleSort() {
        Box.prefs.edit().putString("sort", if (sortByName()) "date" else "name").apply()
        updateTabs()
        if (mode == "movies") renderMovies(0, focus = false)
    }

    private fun showMovies() {
        mode = "movies"
        updateTabs()
        if (movieData == null) loadMovies(null) else renderMovies(remember[dir ?: ""] ?: 0)
    }

    private fun loadMovies(path: String?, selectPath: String? = null) {
        val gen = ++loadGen
        setBusy(true)
        Box.get("/api/movielist", mapOf("dirname" to path), timeoutMs = 30000, ok = { data ->
            if (gen != loadGen) return@get
            setBusy(false)
            var d = data.optString("directory").ifEmpty { path ?: "/media/hdd/movie/" }
            if (!d.endsWith("/")) d += "/"
            if (root == null) root = d
            dir = d
            movieData = data
            if (mode == "movies") renderMovies(null, selectPath)
        }, fail = { err ->
            if (gen != loadGen) return@get
            setBusy(false)
            movieData = null
            crumb.text = ""
            setRows(emptyList(), 0, "$err\n\n" + T("Check the box address: Settings"))
        })
    }

    private fun movieRow(m: JSONObject): Row {
        val len = Fmt.parseLength(m.optString("length"))
        val key = m.optString("filename")
        val posMs = Box.getPos(key)
        val title = m.optString("eventname").ifEmpty { m.optString("filename_stripped").ifEmpty { key.substringAfterLast('/') } }
        val rt = m.optLong("recordingtime")
        val station = m.optString("servicename")
        val size = m.optString("filesize_readable").ifEmpty { Fmt.size(m.optLong("filesize")) }
        val meta = StringBuilder()
        if (station.isNotEmpty()) meta.append(Html.escapeHtml(station)).append("<br/>")
        if (rt > 0) meta.append(Fmt.date(rt, true)).append("<br/>")
        meta.append(T("Duration ")).append(if (len > 0) Fmt.time(len) else "?").append(" &nbsp; ").append(Html.escapeHtml(size))
        if (posMs > 0) meta.append(T("<br/><font color='#4FA3FF'>Watched up to ")).append(Fmt.time(posMs / 1000)).append(T("</font>"))
        var desc = m.optString("description")
        val ext = m.optString("descriptionExtended")
        if (ext.isNotEmpty() && ext != desc) desc = if (desc.isEmpty()) ext else "$desc\n\n$ext"
        return Row(
            type = "movie", title = title, icon = if (posMs > 0) "◐" else "●",
            sub = (if (station.isNotEmpty()) "$station · " else "") + Fmt.date(rt),
            right = if (len > 0) Fmt.time(len) else "", right2 = size,
            progress = if (len > 0 && posMs > 0) (posMs / 1000f / len).coerceIn(0f, 1f) else 0f,
            meta = meta.toString(), desc = Fmt.desc(desc), path = key, ref = m.optString("serviceref"),
            length = len, movie = m
        )
    }

    private fun renderMovies(index: Int?, selectPath: String? = null, focus: Boolean = true) {
        val data = movieData ?: return
        val d = dir ?: return
        val rows = ArrayList<Row>()
        if (d != root) rows.add(Row("up", "..", T("Parent folder"), icon = "↰"))
        val bms = data.optJSONArray("bookmarks")
        val dirs = ArrayList<String>()
        if (bms != null) for (i in 0 until bms.length()) dirs.add(bms.optString(i).trimEnd('/'))
        dirs.sortBy { it.lowercase() }
        for (name in dirs) {
            if (name.isEmpty() || name.startsWith(".") || name == "trashcan") continue
            rows.add(Row("dir", name, T("Folder"), icon = "▸", path = "$d$name/"))
        }
        val ms = ArrayList<JSONObject>()
        val arr = data.optJSONArray("movies")
        if (arr != null) for (i in 0 until arr.length()) arr.optJSONObject(i)?.let { ms.add(it) }
        if (sortByName()) ms.sortWith(compareBy<JSONObject> { it.optString("eventname").lowercase() }.thenByDescending { it.optLong("recordingtime") })
        else ms.sortByDescending { it.optLong("recordingtime") }
        for (m in ms) rows.add(movieRow(m))
        var idx = index ?: (remember[d] ?: 0)
        if (selectPath != null) rows.indexOfFirst { it.path == selectPath }.takeIf { it >= 0 }?.let { idx = it }
        val rel = if (root != null && d.startsWith(root!!)) d.substring(root!!.length).trimEnd('/') else d
        crumb.text = T("Recordings") + (if (rel.isNotEmpty()) " › " + rel.replace("/", " › ") else "") + "  (${ms.size})"
        setRows(rows, idx, T("No recordings in this folder"), focus)
    }

    private fun openDir(path: String, selectPath: String? = null) {
        remember[dir ?: ""] = currentIndex()
        loadMovies(path, selectPath)
    }

    private fun upDir() {
        val d = dir ?: return
        val parent = d.trimEnd('/').substringBeforeLast('/') + "/"
        openDir(parent, d)
    }

    private fun playMovie(r: Row, fromStart: Boolean = false) {
        val m = r.movie ?: return
        val start = {
            val pos = if (fromStart) 0L else maxOf(0L, Box.getPos(r.path) - 5000)
            startActivity(Intent(this, PlayerActivity::class.java).apply {
                putExtra("url", Box.fileUrl(r.path))
                putExtra("title", r.title)
                putExtra("sub", (m.optString("servicename").let { if (it.isEmpty()) "" else "$it · " }) + Fmt.date(m.optLong("recordingtime"), true))
                putExtra("desc", r.desc)
                putExtra("key", r.path)
                putExtra("length", r.length)
                putExtra("start", pos)
            })
        }
        val pos = Box.getPos(r.path)
        if (!fromStart && pos > 30000) {
            AlertDialog.Builder(this, R.style.E2Dialog)
                .setTitle(r.title)
                .setItems(arrayOf(T("Resume from ") + Fmt.time(pos / 1000), T("From the start"))) { _, w ->
                    if (w == 1) playMovie(r, fromStart = true) else start()
                }.show().also { Shots.dialog = it }
        } else start()
    }

    private fun movieMenu(r: Row) {
        AlertDialog.Builder(this, R.style.E2Dialog)
            .setTitle(r.title)
            .setItems(arrayOf(T("Play from the start"), T("Delete recording"), if (sortByName()) T("Sort: newest first") else T("Sort: A–Z"))) { _, w ->
                when (w) {
                    0 -> playMovie(r, fromStart = true)
                    1 -> confirmDelete(r)
                    2 -> toggleSort()
                }
            }.show().also { Shots.dialog = it }
    }

    private fun confirmDelete(r: Row) {
        AlertDialog.Builder(this, R.style.E2Dialog)
            .setTitle(T("Delete the recording?"))
            .setMessage(r.title + "\n" + r.sub)
            .setNegativeButton(T("Cancel"), null)
            .setPositiveButton(T("Delete")) { _, _ ->
                setBusy(true)
                Box.get("/api/moviedelete", mapOf("sRef" to r.ref), ok = { res ->
                    setBusy(false)
                    if (res.optBoolean("result", false) || res.optString("result") == "True") {
                        Box.setPos(r.path, 0)
                        val arr = movieData?.optJSONArray("movies")
                        if (arr != null) for (i in 0 until arr.length()) {
                            if (arr.optJSONObject(i)?.optString("filename") == r.path) { arr.remove(i); break }
                        }
                        renderMovies(maxOf(0, currentIndex() - 0))
                        toast(T("Recording deleted"))
                    } else toast(T("Delete failed: ") + res.optString("message"))
                }, fail = { setBusy(false); toast(T("Delete failed: ") + it) })
            }.show().also { Shots.dialog = it }
    }

    // ---------------------------------------------------------------- channels

    private fun showChannels() {
        mode = "channels"
        updateTabs()
        if (bouquet != null && services.isNotEmpty()) renderServices(remember["ch"] ?: 0)
        else if (bouquets.isNotEmpty()) renderBouquets()
        else loadBouquets()
    }

    private fun loadBouquets() {
        val gen = ++loadGen
        setBusy(true)
        Box.get("/api/getservices", ok = { data ->
            if (gen != loadGen) return@get
            setBusy(false)
            val arr = data.optJSONArray("services")
            val l = ArrayList<JSONObject>()
            if (arr != null) for (i in 0 until arr.length()) arr.optJSONObject(i)?.let { l.add(it) }
            bouquets = l
            if (l.size == 1) openBouquet(l[0]) else renderBouquets()
        }, fail = { err -> if (gen == loadGen) { setBusy(false); crumb.text = T("Channels"); setRows(emptyList(), 0, err) } })
    }

    private fun renderBouquets() {
        bouquet = null
        val rows = bouquets.map { Row("bouquet", it.optString("servicename"), T("Bouquet"), icon = "▸", ref = it.optString("servicereference")) }
        crumb.text = T("Channels")
        setRows(rows, bouquetIndex, T("No bouquets"))
    }

    private fun openBouquet(b: JSONObject) {
        if (bouquets.size > 1) bouquetIndex = currentIndex()
        val gen = ++loadGen
        setBusy(true)
        Box.get("/api/getservices", mapOf("sRef" to b.optString("servicereference")), ok = { data ->
            if (gen != loadGen) return@get
            setBusy(false)
            val arr = data.optJSONArray("services")
            val l = ArrayList<JSONObject>()
            if (arr != null) for (i in 0 until arr.length()) {
                val s = arr.optJSONObject(i) ?: continue
                val ref = s.optString("servicereference")
                if (ref.isEmpty() || ref.startsWith("1:64:") || ref.startsWith("1:320:")) continue   // markers
                l.add(s)
            }
            bouquet = b
            services = l
            now = HashMap()
            renderServices(0)
            loadEpg()
        }, fail = { err -> if (gen == loadGen) { setBusy(false); toast(err) } })
    }

    private fun loadEpg() {
        val b = bouquet ?: return
        Box.get("/api/epgnow", mapOf("bRef" to b.optString("servicereference")), timeoutMs = 20000, ok = { data ->
            val ev = data.optJSONArray("events") ?: return@get
            val m = HashMap<String, JSONObject>()
            for (i in 0 until ev.length()) ev.optJSONObject(i)?.let { m[it.optString("sref")] = it }
            now = m
            if (mode == "channels" && bouquet === b) renderServices(currentIndex(), focus = list.hasFocus())
        }, fail = { })
    }

    private fun renderServices(index: Int, focus: Boolean = true) {
        val t = System.currentTimeMillis() / 1000
        val rows = services.mapIndexed { i, s ->
            val ref = s.optString("servicereference")
            val ev = now[ref]
            var right = ""
            var prog = 0f
            var meta = ""
            var desc = ""
            var sub = ""
            if (ev != null && ev.optString("title").isNotEmpty()) {
                val b = ev.optLong("begin_timestamp")
                val d = ev.optLong("duration_sec")
                sub = ev.optString("title")
                if (b > 0 && d > 0) {
                    right = Fmt.hm(b) + "–" + Fmt.hm(b + d)
                    prog = ((t - b).toFloat() / d).coerceIn(0f, 1f)
                }
                meta = Html.escapeHtml(sub) + if (right.isNotEmpty()) "<br/>$right" else ""
                desc = Fmt.desc(ev.optString("shortdesc").ifEmpty { ev.optString("longdesc") })
            }
            Row("service", s.optString("servicename"), sub, right, icon = "${i + 1}", progress = prog, meta = meta, desc = desc, ref = ref)
        }
        crumb.text = T("Channels › ") + (bouquet?.optString("servicename") ?: "")
        setRows(rows, index, T("No channels in this bouquet"), focus)
    }

    private fun playChannel(index: Int) {
        remember["ch"] = index
        val b = bouquet ?: return
        startActivity(Intent(this, PlayerActivity::class.java).apply {
            putExtra("live", true)
            putExtra("bouquet", b.optString("servicereference"))
            putExtra("refs", services.map { it.optString("servicereference") }.toTypedArray())
            putExtra("names", services.map { it.optString("servicename") }.toTypedArray())
            putExtra("index", index)
        })
    }

    // ---------------------------------------------------------------- programme guide

    /** the bouquet open in the channel list, otherwise the one used last, otherwise the first */
    private fun showEpg() {
        mode = "epg"
        updateTabs()
        val b = bouquet
        if (b != null && services.isNotEmpty()) {
            if (epgBouquet?.optString("servicereference") != b.optString("servicereference")) setEpg(b, services, 0)
            else setEpg(b, epgServices, epg.row)
            return
        }
        if (epgBouquet != null) { setEpg(epgBouquet!!, epgServices, epg.row); return }
        val gen = ++loadGen
        setBusy(true)
        Box.get("/api/getservices", ok = { data ->
            if (gen != loadGen) return@get
            val arr = data.optJSONArray("services")
            val want = Box.prefs.getString("epgBouquet", "")
            var pick: JSONObject? = null
            if (arr != null) for (i in 0 until arr.length()) {
                val o = arr.optJSONObject(i) ?: continue
                if (pick == null || o.optString("servicereference") == want) pick = o
            }
            val p = pick
            if (p == null) { setBusy(false); return@get }
            Box.get("/api/getservices", mapOf("sRef" to p.optString("servicereference")), ok = { sd ->
                if (gen != loadGen) return@get
                setBusy(false)
                val sa = sd.optJSONArray("services")
                val l = ArrayList<JSONObject>()
                if (sa != null) for (i in 0 until sa.length()) {
                    val s = sa.optJSONObject(i) ?: continue
                    val ref = s.optString("servicereference")
                    if (ref.isEmpty() || ref.startsWith("1:64:") || ref.startsWith("1:320:")) continue
                    l.add(s)
                }
                if (mode == "epg") setEpg(p, l, 0)
            }, fail = { err -> if (gen == loadGen) { setBusy(false); toast(err) } })
        }, fail = { err -> if (gen == loadGen) { setBusy(false); toast(err) } })
    }

    // ---------------------------------------------------------------- timers

    private fun refKey(r: String) = r.split(":").take(10).joinToString(":").uppercase()

    private fun loadTimers() {
        Box.get("/api/timerlist", ok = { data ->
            val arr = data.optJSONArray("timers")
            val l = ArrayList<Timer>()
            if (arr != null) for (i in 0 until arr.length()) {
                val o = arr.optJSONObject(i) ?: continue
                l.add(Timer(refKey(o.optString("serviceref")), o.optLong("begin"), o.optLong("end"), o.optLong("eit", -1)))
            }
            timers = l
            epg.invalidate()
        }, fail = { })
    }

    /** the timer that records this programme: the same event id, or a timer covering most of it */
    private fun timerOf(ref: String, ev: EpgEvent): Timer? {
        val key = refKey(ref)
        return timers.firstOrNull { t ->
            t.ref == key && ((ev.id >= 0 && t.eit == ev.id) || minOf(t.end, ev.end) - maxOf(t.begin, ev.begin) > (ev.end - ev.begin) / 2)
        }
    }

    private fun toggleTimer(row: Int, ev: EpgEvent) {
        val ref = epg.refAt(row) ?: return
        val t = timerOf(ref, ev)
        val done = { data: JSONObject ->
            if (data.has("result") && !data.optBoolean("result")) toast(T("Timer") + ": " + data.optString("message"))
            else toast(if (t != null) T("Timer deleted") else T("Timer added") + ": " + ev.title)
            loadTimers()
        }
        val fail = { err: String -> toast(T("Timer") + ": " + err) }
        when {
            t != null -> Box.get("/api/timerdelete", mapOf("sRef" to ref, "begin" to t.begin.toString(), "end" to t.end.toString()), ok = done, fail = fail)
            ev.end <= System.currentTimeMillis() / 1000 -> return
            ev.id < 0 -> toast(T("This programme cannot be recorded (no event id)."))
            else -> Box.get("/api/timeraddbyeventid", mapOf("sRef" to ref, "eventid" to ev.id.toString(), "justplay" to "0"), ok = done, fail = fail)
        }
    }

    private fun setEpg(b: JSONObject, l: List<JSONObject>, row: Int) {
        epgBouquet = b
        epgServices = l
        Box.prefs.edit().putString("epgBouquet", b.optString("servicereference")).apply()
        crumb.text = T("Programme guide") + " › " + b.optString("servicename")
        dTitle.text = ""
        epg.setServices(l.map { it.optString("servicereference") }, l.map { it.optString("servicename") }, row)
        epg.requestFocus()
        loadTimers()
    }

    /** at most two requests at a time */
    private fun queueEpg(ref: String) {
        if (!epgQueue.contains(ref)) epgQueue.add(ref)
        pumpEpg()
    }

    private fun pumpEpg() {
        while (epgActive < 2 && epgQueue.isNotEmpty()) {
            val ref = epgQueue.removeAt(0)
            epgActive++
            Box.get("/api/epgservice", mapOf("sRef" to ref), timeoutMs = 20000, ok = { data ->
                val ev = data.optJSONArray("events")
                val l = ArrayList<EpgEvent>()
                if (ev != null) for (i in 0 until ev.length()) {
                    val o = ev.optJSONObject(i) ?: continue
                    val b = o.optLong("begin_timestamp")
                    val d = o.optLong("duration_sec")
                    val t = o.optString("title")
                    if (b > 0 && d > 0 && t.isNotEmpty()) l.add(EpgEvent(b, b + d, t, o.optString("shortdesc"), o.optString("longdesc"), o.optLong("id", -1)))
                }
                epgActive--
                epg.setEvents(ref, l)
                pumpEpg()
            }, fail = {
                epgActive--
                epg.setEvents(ref, emptyList())
                pumpEpg()
            })
        }
    }

    private fun watchFromEpg(row: Int) {
        val b = epgBouquet ?: return
        // the channel list follows the guide, so channel up/down works during playback
        bouquet = b
        services = epgServices
        playChannel(row)
    }

    private fun epgInfo(row: Int, ev: EpgEvent) {
        val name = epgServices.getOrNull(row)?.optString("servicename") ?: ""
        val rec = epg.refAt(row)?.let { timerOf(it, ev) } != null
        AlertDialog.Builder(this, R.style.E2Dialog)
            .setTitle(ev.title)
            .setMessage("${Fmt.hm(ev.begin)}–${Fmt.hm(ev.end)} · $name" + (if (rec) "   ● " + T("Timer set") else "") + "\n\n${ev.text()}")
            .setPositiveButton(T("Watch channel")) { _, _ -> watchFromEpg(row) }
            .setNeutralButton(if (rec) T("Delete timer") else T("Record")) { _, _ -> toggleTimer(row, ev) }
            .setNegativeButton(T("Close"), null)
            .show().also { Shots.dialog = it }
    }

    // ---------------------------------------------------------------- music

    private fun showMusic() {
        mode = "music"
        updateTabs()
        val d = musicData
        if (d == null) loadMusic(Box.prefs.getString("musicPath", "") ?: "") else renderMusic(musicRemember[d.optString("path")] ?: 0)
    }

    private fun loadMusic(path: String, selectPath: String? = null) {
        val gen = ++loadGen
        setBusy(true)
        Box.get("/e2tvplayer/music", mapOf("path" to path), timeoutMs = 30000, ok = { data ->
            if (gen != loadGen) return@get
            setBusy(false)
            if (data.has("error") && path.isNotEmpty()) { loadMusic(""); return@get }   // the folder used last is gone
            musicData = data
            Box.prefs.edit().putString("musicPath", data.optString("path")).apply()
            if (mode == "music") renderMusic(null, selectPath)
        }, fail = { err ->
            if (gen != loadGen) return@get
            setBusy(false)
            musicData = null
            crumb.text = T("Music")
            setRows(emptyList(), 0, "$err\n\n" + T("Check the box address: Settings"))
        })
    }

    private fun renderMusic(index: Int?, selectPath: String? = null, focus: Boolean = true) {
        val data = musicData ?: return
        val path = data.optString("path")
        val rows = ArrayList<Row>()
        if (path.isNotEmpty()) rows.add(Row("mup", "..", T("Parent folder"), icon = "↰"))
        val dirs = data.optJSONArray("dirs")
        if (dirs != null) for (i in 0 until dirs.length()) dirs.optJSONObject(i)?.let {
            rows.add(Row("mdir", it.optString("name"), if (path.isEmpty()) T("Drive") else T("Folder"), icon = "▸", path = it.optString("path")))
        }
        val files = data.optJSONArray("files")
        if (files != null) for (i in 0 until files.length()) files.optJSONObject(i)?.let { rows.add(trackRow(it)) }
        var idx = index ?: (musicRemember[path] ?: 0)
        if (selectPath != null) rows.indexOfFirst { it.path == selectPath }.takeIf { it >= 0 }?.let { idx = it }
        val rel = path.removePrefix("/media/").replace("/", " › ")
        crumb.text = T("Music") + (if (rel.isNotEmpty()) " › $rel" else "") + (if (files != null && files.length() > 0) "  (${files.length()})" else "")
        setRows(rows, idx, if (path.isEmpty()) T("No drives found under /media") else T("No music in this folder"), focus)
    }

    private fun trackRow(f: JSONObject): Row {
        val dur = f.optLong("duration")
        val artist = f.optString("artist")
        val alb = f.optString("album")
        val meta = StringBuilder()
        if (artist.isNotEmpty()) meta.append(Html.escapeHtml(artist)).append("<br/>")
        if (alb.isNotEmpty()) meta.append(Html.escapeHtml(alb)).append(if (f.optInt("track") > 0) " · " + T("track ") + f.optInt("track") else "").append("<br/>")
        if (dur > 0) meta.append(Fmt.time(dur)).append(" &nbsp; ")
        meta.append(Fmt.size(f.optLong("size")))
        if (f.optBoolean("lyrics")) meta.append(" &nbsp; ").append(T("♫ lyrics"))
        return Row(
            type = "track", title = f.optString("title").ifEmpty { f.optString("name") }, icon = "♪",
            sub = listOf(artist, alb).filter { it.isNotEmpty() }.joinToString(" · ").ifEmpty { f.optString("name") },
            right = if (dur > 0) Fmt.time(dur) else "", meta = meta.toString(), path = f.optString("path"), file = f
        )
    }

    private fun openMusicDir(path: String, selectPath: String? = null) {
        musicData?.let { musicRemember[it.optString("path")] = currentIndex() }
        loadMusic(path, selectPath)
    }

    private fun musicUp() {
        val d = musicData ?: return
        val path = d.optString("path")
        if (path.isEmpty()) return
        openMusicDir(if (d.isNull("parent")) "" else d.optString("parent"), path)
    }

    private fun playMusic(r: Row) {
        val d = musicData ?: return
        val files = d.optJSONArray("files") ?: return
        val i = (0 until files.length()).indexOfFirst { files.optJSONObject(it)?.optString("path") == r.path }
        if (i < 0) return
        musicRemember[d.optString("path")] = currentIndex()
        startActivity(Intent(this, MusicActivity::class.java).apply {
            putExtra("files", files.toString())
            putExtra("index", i)
        })
    }

    // ---------------------------------------------------------------- radio

    /** A radio page: home, favourites/recent/stations (station JSON) or countries/languages. */
    class RadioLevel(val kind: String, val title: String, val items: JSONArray, var index: Int = 0)

    private fun showRadio() {
        mode = "radio"
        updateTabs()
        if (radioStack.isEmpty() || radioHome == null) loadRadioHome(0) else renderRadio(radioStack.last().index)
    }

    private fun loadRadioHome(index: Int) {
        val gen = ++loadGen
        setBusy(true)
        Box.get("/e2tvplayer/radio", mapOf("lang" to I18n.cur()), timeoutMs = 20000, ok = { h ->
            if (gen != loadGen) return@get
            setBusy(false)
            if (h.has("error")) { radioFailed(h.optString("error")); return@get }
            radioHome = h
            radioStack.clear()
            radioStack.add(RadioLevel("home", "", JSONArray()))
            if (mode == "radio") renderRadio(index)
        }, fail = { err -> if (gen == loadGen) radioFailed(err) })
    }

    private fun radioFailed(err: String) {
        setBusy(false)
        radioHome = null
        radioStack.clear()
        crumb.text = T("Radio")
        setRows(emptyList(), 0, "$err\n\n" + T("Check the box address: Settings"))
    }

    private fun isRadioFav(uuid: String): Boolean {
        val f = radioHome?.optJSONArray("favs") ?: return false
        return (0 until f.length()).any { f.optJSONObject(it)?.optString("uuid") == uuid }
    }

    private fun stationRow(s: JSONObject): Row {
        val tags = s.optJSONArray("tags")
        val tagList = if (tags == null) emptyList() else (0 until tags.length()).map { tags.optString(it) }
        val codec = s.optString("codec") + (if (s.optInt("bitrate") > 0) " " + s.optInt("bitrate") + " kbit/s" else "")
        val meta = StringBuilder()
        if (s.optString("country").isNotEmpty()) meta.append(Html.escapeHtml(s.optString("country")))
            .append(if (s.optString("language").isNotEmpty()) " · " + Html.escapeHtml(s.optString("language")) else "").append("<br/>")
        if (tagList.isNotEmpty()) meta.append(Html.escapeHtml(tagList.joinToString(", "))).append("<br/>")
        meta.append(Html.escapeHtml(codec + if (s.optBoolean("hls")) " · HLS" else ""))
        val home = s.optString("homepage").removePrefix("https://").removePrefix("http://").trimEnd('/')
        if (home.isNotEmpty()) meta.append("<br/>").append(Html.escapeHtml(home))
        val uuid = s.optString("uuid")
        return Row(
            type = "station", title = s.optString("name"), icon = "◉",
            sub = (listOf(s.optString("country"), codec.trim()) + tagList).filter { it.isNotEmpty() }.joinToString(" · "),
            right = if (isRadioFav(uuid)) "★" else "", meta = meta.toString(), path = uuid, file = s
        )
    }

    private fun renderRadio(index: Int?, focus: Boolean = true) {
        val level = radioStack.lastOrNull() ?: return
        val h = radioHome ?: return
        val rows = ArrayList<Row>()
        when (level.kind) {
            "home" -> {
                val favs = h.optJSONArray("favs")?.length() ?: 0
                val recent = h.optJSONArray("recent")?.length() ?: 0
                rows.add(Row("rfavs", T("Favourites"), favs.toString() + T(" stations"), icon = "★"))
                rows.add(Row("rrecent", T("Recently played"), recent.toString() + T(" stations"), icon = "↺"))
                h.optJSONObject("region")?.takeIf { it.optString("code").isNotEmpty() }?.let {
                    rows.add(Row("rregion", it.optString("name").ifEmpty { it.optString("code") },
                        if (it.optString("kind") == "language") T("Stations in this language") else T("Stations of this country"), icon = "▸"))
                }
                rows.add(Row("rcountries", T("Countries"), T("Choose the stations by country"), icon = "▸"))
                rows.add(Row("rlanguages", T("Languages"), T("Choose the stations by language"), icon = "▸"))
            }
            "countries", "languages" -> for (i in 0 until level.items.length()) level.items.optJSONObject(i)?.let {
                rows.add(Row(if (level.kind == "countries") "rcountry" else "rlanguage", it.optString("name"), "", icon = "▸",
                    right = it.optInt("count").toString(), ref = it.optString("code")))
            }
            else -> for (i in 0 until level.items.length()) level.items.optJSONObject(i)?.let { rows.add(stationRow(it)) }
        }
        val title = when (level.kind) { "home" -> ""; "rfavs" -> T("Favourites"); "rrecent" -> T("Recently played"); else -> level.title }
        crumb.text = T("Radio") + (if (title.isNotEmpty()) " › $title" else "") + (if (level.kind != "home") "  (${level.items.length()})" else "")
        val empty = when (level.kind) {
            "rfavs" -> T("No favourites yet: green adds the station chosen")
            "rrecent" -> T("No stations played yet")
            else -> T("No stations")
        }
        setRows(rows, index ?: level.index, empty, focus)
    }

    private fun pushRadio(level: RadioLevel) {
        radioStack.lastOrNull()?.index = currentIndex()
        radioStack.add(level)
        renderRadio(0)
    }

    private fun popRadio() {
        radioStack.removeAt(radioStack.size - 1)
        val level = radioStack.last()
        if (level.kind == "home") loadRadioHome(level.index) else renderRadio(level.index)   // the favourites may have changed
    }

    private fun openRadioItems(kind: String, title: String) {
        setBusy(true)
        Box.get("/e2tvplayer/radio", mapOf("list" to kind), timeoutMs = 20000, ok = { r ->
            setBusy(false)
            if (r.has("error")) { toast(r.optString("error")); return@get }
            pushRadio(RadioLevel(kind, title, r.optJSONArray("items") ?: JSONArray()))
        }, fail = { err -> setBusy(false); toast(err) })
    }

    private fun openRadioStations(by: String, code: String, name: String, remember: Boolean) {
        setBusy(true)
        Box.get("/e2tvplayer/radio", mapOf("by" to by, "value" to code, "remember" to (if (remember) "1" else "0"), "name" to name),
            timeoutMs = 20000, ok = { r ->
                setBusy(false)
                if (r.has("error")) { toast(r.optString("error")); return@get }
                if (remember) radioHome?.put("region", JSONObject().put("kind", by).put("code", code).put("name", name))
                pushRadio(RadioLevel("stations", name, r.optJSONArray("stations") ?: JSONArray()))
            }, fail = { err -> setBusy(false); toast(err) })
    }

    private fun toggleRadioFav(pos: Int) {
        val r = adapter.rows.getOrNull(pos)?.takeIf { it.type == "station" } ?: return
        val s = r.file ?: return
        val on = !isRadioFav(r.path)
        Box.get("/e2tvplayer/radio/fav", mapOf("uuid" to r.path, "on" to if (on) "1" else "0"), ok = { res ->
            if (res.has("error")) { toast(res.optString("error")); return@get }
            radioFavChanged(s, on)
            toast((if (on) T("Added to favourites: ") else T("Removed from favourites: ")) + r.title)
            val level = radioStack.lastOrNull()
            if (level?.kind == "rfavs") {
                radioStack[radioStack.size - 1] = RadioLevel("rfavs", level.title, radioHome?.optJSONArray("favs") ?: JSONArray())
            }
            renderRadio(pos.coerceAtMost(maxOf(0, (radioStack.lastOrNull()?.items?.length() ?: 1) - 1)))
        }, fail = { err -> toast(err) })
    }

    private fun radioFavChanged(s: JSONObject, on: Boolean) {
        val h = radioHome ?: return
        val old = h.optJSONArray("favs") ?: JSONArray()
        val favs = JSONArray()
        for (i in 0 until old.length()) old.optJSONObject(i)?.takeIf { it.optString("uuid") != s.optString("uuid") }?.let { favs.put(it) }
        if (on) favs.put(s)
        h.put("favs", favs)
    }

    /** back from playing: favourites and recent may have changed; the list returns to the station played last */
    private fun refreshRadio(uuid: String) {
        Box.get("/e2tvplayer/radio", mapOf("lang" to I18n.cur()), timeoutMs = 20000, ok = { h ->
            if (h.has("error") || mode != "radio" || radioStack.isEmpty()) return@get
            radioHome = h
            val level = radioStack.last()
            if (level.kind == "rfavs" || level.kind == "rrecent") {
                radioStack[radioStack.size - 1] = RadioLevel(level.kind, level.title,
                    h.optJSONArray(if (level.kind == "rfavs") "favs" else "recent") ?: JSONArray(), level.index)
            }
            renderRadio(null)
            adapter.rows.indexOfFirst { it.path == uuid }.takeIf { it >= 0 }?.let { renderRadio(it) }
        }, fail = { })
    }

    private fun playStation(pos: Int) {
        val level = radioStack.lastOrNull() ?: return
        val stations = JSONArray()
        var index = 0
        for (i in adapter.rows.indices) {
            val r = adapter.rows[i]
            if (r.type != "station") continue
            if (i == pos) index = stations.length()
            stations.put(JSONObject(r.file.toString()).put("fav", isRadioFav(r.path)))
        }
        level.index = pos
        startActivity(Intent(this, MusicActivity::class.java).apply {
            putExtra("stations", stations.toString())
            putExtra("index", index)
        })
    }

    // ---------------------------------------------------------------- settings

    private fun settings() {
        val box = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(48, 24, 48, 0) }
        val info = TextView(this).apply {
            text = T("IP address of the Enigma2 box (e.g. 192.168.1.10). OpenWebif must be enabled on port 80.")
            setTextColor(0xFFC9D1D9.toInt())
        }
        val edit = EditText(this).apply {
            setText(Box.host)
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
            setSingleLine()
            setSelection(text.length)
        }
        box.addView(info)
        box.addView(edit)
        val langAtOpen = I18n.pref()
        val lang = TextView(this).apply {
            text = T("App language") + ":  ◀ " + I18n.label() + " ▶"
            setTextColor(0xFFC9D1D9.toInt())
            setPadding(0, 24, 0, 8)
            isFocusable = true
            isClickable = true
            setBackgroundResource(android.R.drawable.list_selector_background)
        }
        val relabel = { lang.text = T("App language") + ":  ◀ " + I18n.label() + " ▶" }
        lang.setOnClickListener { I18n.cycle(1); relabel() }
        lang.setOnKeyListener { _, k, e ->
            if (e.action == KeyEvent.ACTION_DOWN && (k == KeyEvent.KEYCODE_DPAD_LEFT || k == KeyEvent.KEYCODE_DPAD_RIGHT)) {
                I18n.cycle(if (k == KeyEvent.KEYCODE_DPAD_LEFT) -1 else 1); relabel(); true
            } else false
        }
        box.addView(lang)
        box.addView(prefRows())
        if (Update.available.isNotEmpty()) {
            box.addView(TextView(this).apply {
                text = T("⬆ Update to version {v} (OK)").replace("{v}", Update.available)
                setTextColor(0xFFFFD34D.toInt())
                setPadding(0, 20, 0, 4)
                isFocusable = true
                isClickable = true
                setBackgroundResource(android.R.drawable.list_selector_background)
                setOnClickListener { Update.install(this@MainActivity) }
            })
        }
        AlertDialog.Builder(this, R.style.E2Dialog)
            .setTitle(T("Settings – E2TVPlayer ") + BuildConfigCompat.version(this))
            .setView(android.widget.ScrollView(this).apply { addView(box) })
            .setPositiveButton(T("Save")) { _, _ -> setHost(edit.text.toString()) }
            .setNeutralButton(T("Find box")) { _, _ -> findBox(first = false) }
            .setNegativeButton(T("Cancel"), null)
            .setOnDismissListener { if (I18n.pref() != langAtOpen && I18n.cur() != langCur) recreate() }
            .show().also { Shots.dialog = it }
    }

    /** audio and subtitle preference rows (Prefs); a mode change shows or hides the choice rows */
    private fun prefRows(): LinearLayout {
        val wrap = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        fun text(k: String) = Prefs.label(k) + ":  ◀ " + Prefs.name(Prefs.get(k)) + " ▶"
        fun build(focus: String?) {
            wrap.removeAllViews()
            for (k in Prefs.rows()) {
                val row = TextView(this).apply {
                    this.text = text(k)
                    setTextColor(0xFFC9D1D9.toInt())
                    setPadding(0, if (k.endsWith("Mode") || k == "liveArrows" || k == "startView") 16 else 4, 0, 4)
                    isFocusable = true
                    isClickable = true
                    setBackgroundResource(android.R.drawable.list_selector_background)
                    tag = "pref_$k"
                }
                val change = { d: Int ->
                    Prefs.cycle(k, d)
                    if (k.endsWith("Mode")) build(k) else row.text = text(k)
                }
                row.setOnClickListener { change(1) }
                row.setOnKeyListener { _, c, e ->
                    if (e.action == KeyEvent.ACTION_DOWN && (c == KeyEvent.KEYCODE_DPAD_LEFT || c == KeyEvent.KEYCODE_DPAD_RIGHT)) {
                        change(if (c == KeyEvent.KEYCODE_DPAD_LEFT) -1 else 1)
                        true
                    } else false
                }
                wrap.addView(row)
                if (k == focus) row.post { row.requestFocus() }
            }
        }
        build(null)
        return wrap
    }

    private fun setHost(h: String) {
        val v = h.trim().removePrefix("http://").trimEnd('/')
        if (v.isEmpty()) return
        Box.host = v
        root = null; dir = null; movieData = null; remember.clear()
        musicData = null; musicRemember.clear(); Box.prefs.edit().remove("musicPath").apply()
        radioHome = null; radioStack.clear()
        bouquets = emptyList(); bouquet = null; services = emptyList()
        refreshStatus()
        Update.check(this)
        if (!started) showStart() else when (mode) { "movies" -> showMovies(); "music" -> showMusic(); "radio" -> showRadio(); else -> showChannels() }
    }

    private var started = false

    /** the first view: Settings → Start view (the guide by default) */
    private fun showStart() {
        started = true
        when (Prefs.get("startView")) { "movies" -> showMovies(); "channels" -> showChannels(); "music" -> showMusic(); "radio" -> showRadio(); else -> showEpg() }
    }

    private fun findBox(first: Boolean) {
        setBusy(true)
        crumb.text = T("Searching for the box on the network…")
        Box.discover(this) { found ->
            setBusy(false)
            when {
                found.size == 1 -> { toast(T("Box found: ") + found[0]); setHost(found[0]) }
                found.size > 1 -> AlertDialog.Builder(this, R.style.E2Dialog)
                    .setTitle(T("Choose a box"))
                    .setItems(found.toTypedArray()) { _, w -> setHost(found[w]) }
                    .show().also { Shots.dialog = it }
                else -> {
                    crumb.text = ""
                    AlertDialog.Builder(this, R.style.E2Dialog)
                        .setTitle(T("Box not found"))
                        .setMessage(T("No box with the E2TVPlayer plugin was found on the network. Enter the address manually."))
                        .setPositiveButton(T("Enter address")) { _, _ -> settings() }
                        .setNegativeButton(if (first) T("Close") else T("Cancel"), null)
                        .show().also { Shots.dialog = it }
                }
            }
        }
    }

    private fun toast(msg: String) = android.widget.Toast.makeText(this, msg, android.widget.Toast.LENGTH_LONG).show()

    // ---------------------------------------------------------------- keys

    private fun activate(pos: Int) {
        val r = adapter.rows.getOrNull(pos) ?: return
        when (r.type) {
            "up" -> upDir()
            "dir" -> openDir(r.path)
            "movie" -> { remember[dir ?: ""] = pos; playMovie(r) }
            "bouquet" -> bouquets.firstOrNull { it.optString("servicereference") == r.ref }?.let { openBouquet(it) }
            "service" -> playChannel(pos)
            "mup" -> musicUp()
            "mdir" -> openMusicDir(r.path)
            "track" -> playMusic(r)
            "station" -> playStation(pos)
            "rfavs", "rrecent" -> radioHome?.optJSONArray(if (r.type == "rfavs") "favs" else "recent")?.let {
                pushRadio(RadioLevel(r.type, r.title, it))
            }
            "rregion" -> radioHome?.optJSONObject("region")?.let { openRadioStations(it.optString("kind"), it.optString("code"), it.optString("name"), false) }
            "rcountries", "rlanguages" -> openRadioItems(if (r.type == "rcountries") "countries" else "languages", r.title)
            "rcountry", "rlanguage" -> openRadioStations(if (r.type == "rcountry") "country" else "language", r.ref, r.title, true)
        }
    }

    private fun longPress(pos: Int) {
        val r = adapter.rows.getOrNull(pos) ?: return
        if (r.type == "movie") movieMenu(r)
        if (r.type == "station") toggleRadioFav(pos)
    }

    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        if (event.keyCode == KeyEvent.KEYCODE_BACK) {
            if (event.action == KeyEvent.ACTION_UP) back()
            return true
        }
        // ▲ from the top row of the list: always to the active tab (not the nearest)
        if (event.keyCode == KeyEvent.KEYCODE_DPAD_UP && event.action == KeyEvent.ACTION_DOWN &&
            list.hasFocus() && currentIndex() == 0) {
            activeTab().requestFocus()
            return true
        }
        // colour keys and the menu key of the TV remote on devices that have them
        if (event.action == KeyEvent.ACTION_DOWN && event.repeatCount == 0) {
            val pos = currentIndex()
            when (event.keyCode) {
                KeyEvent.KEYCODE_PROG_RED, KeyEvent.KEYCODE_MEDIA_RECORD -> {
                    if (mode == "epg") { epg.selected?.let { toggleTimer(epg.row, it) }; return true }
                    adapter.rows.getOrNull(pos)?.takeIf { it.type == "movie" }?.let { confirmDelete(it) }
                    return true
                }
                KeyEvent.KEYCODE_PROG_GREEN -> { if (mode == "radio") toggleRadioFav(pos) else toggleSort(); return true }
                KeyEvent.KEYCODE_PROG_YELLOW -> {
                    // guide -> radio -> recordings -> music -> channels -> guide
                    when (mode) { "epg" -> showRadio(); "radio" -> showMovies(); "movies" -> showMusic(); "music" -> showChannels(); else -> showEpg() }
                    return true
                }
                KeyEvent.KEYCODE_PROG_BLUE, KeyEvent.KEYCODE_SETTINGS -> { settings(); return true }
                KeyEvent.KEYCODE_MENU -> { if (list.hasFocus()) { longPress(pos); return true } }
                KeyEvent.KEYCODE_MEDIA_PLAY, KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE -> { if (list.hasFocus()) { activate(pos); return true } }
            }
        }
        return super.dispatchKeyEvent(event)
    }

    private fun back() {
        val focusInList = list.hasFocus()
        when {
            mode == "movies" && dir != null && dir != root -> upDir()
            mode == "channels" && bouquet != null && bouquets.size > 1 -> renderBouquets()
            mode == "channels" -> showMovies()
            mode == "epg" -> showChannels()
            mode == "music" && musicData?.optString("path").orEmpty().isNotEmpty() -> musicUp()
            mode == "music" -> showMovies()
            mode == "radio" && radioStack.size > 1 -> popRadio()
            mode == "radio" -> showMovies()
            !focusInList && adapter.rows.isNotEmpty() -> setRows(adapter.rows, 0, "")
            else -> confirmExit()
        }
    }

    private fun confirmExit() {
        AlertDialog.Builder(this, R.style.E2Dialog)
            .setTitle(T("Quit E2TVPlayer?"))
            .setPositiveButton(T("Yes")) { _, _ -> finish() }
            .setNegativeButton(T("No"), null)
            .show().also { Shots.dialog = it }
    }

    // ---------------------------------------------------------------- list

    inner class RowAdapter : RecyclerView.Adapter<RowAdapter.VH>() {
        var rows: List<Row> = emptyList()

        inner class VH(v: View) : RecyclerView.ViewHolder(v) {
            val ic: TextView = v.findViewById(R.id.ic)
            val t: TextView = v.findViewById(R.id.t)
            val s: TextView = v.findViewById(R.id.s)
            val r: TextView = v.findViewById(R.id.right)
            val r2: TextView = v.findViewById(R.id.right2)
            val bar: View = v.findViewById(R.id.bar)
        }

        override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): VH {
            val v = LayoutInflater.from(parent.context).inflate(R.layout.item_row, parent, false)
            val vh = VH(v)
            v.setOnClickListener { activate(vh.bindingAdapterPosition) }
            v.setOnLongClickListener { longPress(vh.bindingAdapterPosition); true }
            v.setOnFocusChangeListener { _, has ->
                if (has) details(rows.getOrNull(vh.bindingAdapterPosition))
                vh.t.setTextColor(if (has) 0xFFFFFFFF.toInt() else if (rows.getOrNull(vh.bindingAdapterPosition)?.type in DIR_TYPES) 0xFFFFD479.toInt() else 0xFFE6E6E6.toInt())
            }
            return vh
        }

        override fun onBindViewHolder(h: VH, pos: Int) {
            val r = rows[pos]
            h.ic.text = r.icon
            h.t.text = r.title
            h.s.text = r.sub
            h.s.visibility = if (r.sub.isEmpty()) View.GONE else View.VISIBLE
            h.r.text = r.right
            h.r2.text = r.right2
            val isDir = r.type in DIR_TYPES
            h.t.setTextColor(if (h.itemView.hasFocus()) 0xFFFFFFFF.toInt() else if (isDir) 0xFFFFD479.toInt() else 0xFFE6E6E6.toInt())
            val lp = h.bar.layoutParams
            val full = (h.itemView.width.takeIf { it > 0 } ?: list.width) - (h.bar.left.takeIf { it > 0 } ?: 80) - 120
            lp.width = if (r.progress > 0) maxOf(4, (full * r.progress).toInt()) else 0
            h.bar.layoutParams = lp
            h.bar.visibility = if (r.progress > 0) View.VISIBLE else View.GONE
        }

        override fun getItemCount() = rows.size
    }
}

/** rows drawn in the folder colour */
private val DIR_TYPES = setOf("dir", "up", "bouquet", "mdir", "mup")

object BuildConfigCompat {
    fun version(a: Activity): String = try {
        a.packageManager.getPackageInfo(a.packageName, 0).versionName ?: ""
    } catch (_: Exception) { "" }
}
