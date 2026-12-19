// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 E2TVPlayer contributors
package fi.e2tvplayer

import android.app.Activity
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.Typeface
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.util.LruCache
import android.util.TypedValue
import android.view.Gravity
import android.view.KeyEvent
import android.view.View
import android.view.WindowManager
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.ScrollView
import android.widget.TextView
import androidx.media3.common.MediaItem
import androidx.media3.common.Metadata
import androidx.media3.common.MimeTypes
import androidx.media3.extractor.metadata.icy.IcyInfo
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.exoplayer.DefaultRenderersFactory
import androidx.media3.exoplayer.ExoPlayer
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.Executors

/** Cover pictures from the box (/e2tvplayer/music/cover), scaled down and kept for a while. */
object Covers {
    private val pool = Executors.newFixedThreadPool(2)
    private val main = Handler(Looper.getMainLooper())
    private val cache = object : LruCache<String, Bitmap>(24 * 1024 * 1024) {
        override fun sizeOf(key: String, value: Bitmap) = value.byteCount
    }
    private val missing = HashSet<String>()

    fun url(path: String) = Box.url("/e2tvplayer/music/cover", mapOf("path" to path))

    /** a radio station's logo, fetched and kept by the box */
    fun logoUrl(uuid: String) = Box.url("/e2tvplayer/radio/logo", mapOf("uuid" to uuid))

    /** shows the cover of a folder or a file in v, or hides v when there is none */
    fun load(path: String, v: ImageView, max: Int = 600, done: (Boolean) -> Unit = {}) = loadUrl(url(path), v, max, done)

    fun loadUrl(u: String, v: ImageView, max: Int = 600, done: (Boolean) -> Unit = {}) {
        v.tag = u
        cache.get(u)?.let { v.setImageBitmap(it); v.visibility = View.VISIBLE; done(true); return }
        v.setImageDrawable(null)
        v.visibility = View.INVISIBLE
        if (synchronized(missing) { u in missing }) { done(false); return }
        pool.execute {
            val bmp = try { fetch(u, max) } catch (_: Exception) { null }
            main.post {
                if (bmp != null) cache.put(u, bmp) else synchronized(missing) { missing.add(u) }
                if (v.tag != u) return@post
                if (bmp != null) { v.setImageBitmap(bmp); v.visibility = View.VISIBLE }
                done(bmp != null)
            }
        }
    }

    private fun fetch(u: String, max: Int): Bitmap? {
        val c = URL(u).openConnection() as HttpURLConnection
        c.connectTimeout = 8000
        c.readTimeout = 15000
        try {
            if (c.responseCode != 200) return null
            val data = c.inputStream.use { it.readBytes() }
            val o = BitmapFactory.Options().apply { inJustDecodeBounds = true }
            BitmapFactory.decodeByteArray(data, 0, data.size, o)
            var s = 1
            while (o.outWidth / (s * 2) >= max && o.outHeight / (s * 2) >= max) s *= 2
            return BitmapFactory.decodeByteArray(data, 0, data.size, BitmapFactory.Options().apply { inSampleSize = s })
        } finally {
            c.disconnect()
        }
    }
}

/**
 * Music on the box: the tracks of a folder one after another with the cover, tags, progress and
 * lyrics. Timed lyrics (LRC) follow the song, plain text scrolls along with the playing position.
 * With "stations" the same screen plays internet radio: the logo, the station and the song titles
 * the stream sends (ICY metadata, which ExoPlayer reads itself).
 */
class MusicActivity : Activity() {

    companion object {
        /** the track played last: the list returns to its row */
        var lastPath: String? = null
        /** the radio station played last (uuid) */
        var lastStation: String? = null
    }

    private var radio = false
    private var stations: List<JSONObject> = emptyList()
    private var stationIndex = 0
    private var stationGen = 0
    private var nowTitle = ""
    private val titles = ArrayList<String>()
    private lateinit var keysText: TextView

    private lateinit var player: ExoPlayer
    private val ui = Handler(Looper.getMainLooper())
    private var files: List<JSONObject> = emptyList()
    private lateinit var cover: ImageView
    private lateinit var note: TextView
    private lateinit var title: TextView
    private lateinit var artist: TextView
    private lateinit var album: TextView
    private lateinit var lyrBox: ScrollView
    private lateinit var lyrLines: LinearLayout
    private lateinit var bar: ProgressBar
    private lateinit var time: TextView
    private lateinit var state: TextView
    private var lrc: List<Pair<Double, String>>? = null
    private var plain = false
    private var line = -1
    private var lyrGen = 0
    private var lyricsHidden = false

    private fun dp(v: Int) = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v.toFloat(), resources.displayMetrics).toInt()

    private fun text(size: Float, color: Int, bold: Boolean = false) = TextView(this).apply {
        setTextSize(TypedValue.COMPLEX_UNIT_SP, size)
        setTextColor(color)
        if (bold) typeface = Typeface.DEFAULT_BOLD
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        radio = intent.hasExtra("stations")
        val arr = JSONArray(intent.getStringExtra(if (radio) "stations" else "files") ?: "[]")
        val items = (0 until arr.length()).mapNotNull { arr.optJSONObject(it) }
        if (items.isEmpty()) { finish(); return }
        if (radio) stations = items else files = items
        buildUi()

        player = ExoPlayer.Builder(this, DefaultRenderersFactory(this)
            .setEnableDecoderFallback(true)
            .setExtensionRendererMode(DefaultRenderersFactory.EXTENSION_RENDERER_MODE_ON)).build()
        if (!radio) {
            player.setMediaItems(files.map { MediaItem.Builder().setUri(Box.url("/e2tvplayer/music/file", mapOf("path" to it.optString("path")))).setMediaId(it.optString("path")).build() },
                intent.getIntExtra("index", 0).coerceIn(0, files.size - 1), 0)
        }
        player.addListener(object : Player.Listener {
            override fun onMediaItemTransition(mediaItem: MediaItem?, reason: Int) { if (!radio) showTrack() }
            override fun onPlaybackStateChanged(s: Int) {
                if (s == Player.STATE_ENDED) {
                    if (radio) state.text = T("The station stopped sending.") else finish()   // the folder has played
                    return
                }
                updateState()
            }
            override fun onIsPlayingChanged(isPlaying: Boolean) = updateState()
            override fun onMetadata(metadata: Metadata) {
                for (i in 0 until metadata.length()) {
                    val e = metadata.get(i)
                    if (e is IcyInfo && radio) e.title?.let { showNow(it.trim()) }
                }
            }
            override fun onPlayerError(e: PlaybackException) {
                android.util.Log.e("E2TVPlayer", (if (radio) "radio" else "music") + " error", e)
                state.text = T("Playback error") + ": " + e.errorCodeName
                // the next track may play: a format the device cannot decode should not stop the folder
                if (!radio && player.hasNextMediaItem()) ui.postDelayed({ player.seekToNextMediaItem(); player.prepare(); player.play() }, 2000)
            }
        })
        if (radio) {
            playStation(intent.getIntExtra("index", 0))
        } else {
            player.prepare()
            player.play()
            showTrack()
        }
        ui.post(ticker)
    }

    private fun buildUi() {
        val root = FrameLayout(this).apply { setBackgroundColor(0xFF0D1520.toInt()) }
        val art = FrameLayout(this).apply { setBackgroundColor(0xFF16202D.toInt()) }
        note = text(110f, 0xFF2B3A4E.toInt()).apply { this.text = "♪"; gravity = Gravity.CENTER }
        cover = ImageView(this).apply { scaleType = ImageView.ScaleType.FIT_CENTER }
        art.addView(note, FrameLayout.LayoutParams(-1, -1))
        art.addView(cover, FrameLayout.LayoutParams(-1, -1))
        root.addView(art, FrameLayout.LayoutParams(dp(320), dp(320)).apply { leftMargin = dp(40); topMargin = dp(40) })

        val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        title = text(24f, Color.WHITE, bold = true).apply { maxLines = 2 }
        artist = text(17f, 0xFFFFD479.toInt()).apply { setSingleLine(); setPadding(0, dp(6), 0, 0) }
        album = text(13f, 0xFF8B98A8.toInt()).apply { setSingleLine(); setPadding(0, dp(4), 0, dp(10)) }
        lyrLines = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(0, 0, 0, dp(120)) }
        lyrBox = ScrollView(this).apply { isVerticalScrollBarEnabled = false; isFocusable = false; addView(lyrLines) }
        col.addView(title)
        col.addView(artist)
        col.addView(album)
        col.addView(lyrBox, LinearLayout.LayoutParams(-1, dp(200)))
        root.addView(col, FrameLayout.LayoutParams(-1, -2).apply { leftMargin = dp(390); topMargin = dp(40); rightMargin = dp(40) })

        bar = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
            max = 1000
            progressDrawable = getDrawable(R.drawable.progress_track)
        }
        root.addView(bar, FrameLayout.LayoutParams(-1, dp(6)).apply { leftMargin = dp(40); rightMargin = dp(150); topMargin = dp(400) })
        time = text(16f, 0xFFE6E6E6.toInt()).apply { gravity = Gravity.RIGHT }
        root.addView(time, FrameLayout.LayoutParams(dp(130), -2).apply { gravity = Gravity.RIGHT; rightMargin = dp(40); topMargin = dp(390) })
        state = text(16f, 0xFFFFD479.toInt())
        root.addView(state, FrameLayout.LayoutParams(-1, -2).apply { leftMargin = dp(40); topMargin = dp(420) })
        keysText = text(13f, 0xFF7D8A99.toInt()).apply {
            this.text = if (radio) T("▲▼ previous/next station   ·   OK pause   ·   green favourite   ·   INFO titles   ·   BACK stop")
            else T("▲▼ previous/next track   ·   ◀▶ 10 s   ·   OK pause   ·   INFO lyrics   ·   BACK stop")
        }
        root.addView(keysText, FrameLayout.LayoutParams(-1, -2).apply { leftMargin = dp(40); rightMargin = dp(40); topMargin = dp(480) })
        setContentView(root)
    }

    private fun current(): JSONObject? = files.getOrNull(player.currentMediaItemIndex)

    private fun showTrack() {
        val f = current() ?: return
        val path = f.optString("path")
        lastPath = path
        title.text = f.optString("title").ifEmpty { f.optString("name") }
        artist.text = f.optString("artist")
        val alb = f.optString("album")
        album.text = (if (alb.isNotEmpty()) "$alb · " else "") + "${player.currentMediaItemIndex + 1} / ${files.size}"
        note.visibility = View.VISIBLE
        Covers.load(path, cover) { found -> note.visibility = if (found) View.GONE else View.VISIBLE }
        lrc = null
        plain = false
        line = -1
        renderLyrics(null)
        val gen = ++lyrGen
        if (f.optBoolean("lyrics")) {
            Box.get("/e2tvplayer/music/lyrics", mapOf("path" to path), ok = { r ->
                if (gen != lyrGen || isFinishing) return@get
                when (r.optString("type")) {
                    "lrc" -> {
                        val a = r.optJSONArray("lines") ?: JSONArray()
                        lrc = (0 until a.length()).mapNotNull { i -> a.optJSONArray(i)?.let { it.optDouble(0) to it.optString(1) } }
                        renderLyrics(null)
                    }
                    "text" -> { plain = true; renderLyrics(r.optString("text")) }
                }
                tick()
            }, fail = { })
        }
        updateState()
    }

    // ---------------------------------------------------------------- radio

    private fun playStation(i: Int) {
        val n = stations.size
        stationIndex = ((i % n) + n) % n
        val s = stations[stationIndex]
        val uuid = s.optString("uuid")
        val gen = ++stationGen
        lastStation = uuid
        title.text = s.optString("name")
        artist.text = ""
        stationInfo()
        note.text = "◉"
        note.visibility = View.VISIBLE
        if (s.optBoolean("logo")) Covers.loadUrl(Covers.logoUrl(uuid), cover) { found -> note.visibility = if (found) View.GONE else View.VISIBLE }
        else { cover.tag = null; cover.setImageDrawable(null) }
        nowTitle = ""
        titles.clear()
        renderTitles()
        player.stop()
        state.text = T("Buffering…")
        // the box records the play (recently played) and gives the stream address
        Box.get("/e2tvplayer/radio/play", mapOf("uuid" to uuid), ok = { r ->
            if (gen != stationGen || isFinishing) return@get
            if (r.has("error")) { state.text = r.optString("error"); return@get }
            val st = r.optJSONObject("station") ?: s
            val b = MediaItem.Builder().setUri(r.optString("url").ifEmpty { st.optString("url") }).setMediaId(uuid)
            if (st.optBoolean("hls")) b.setMimeType(MimeTypes.APPLICATION_M3U8)
            player.setMediaItem(b.build())
            player.prepare()
            player.play()
        }, fail = { err -> if (gen == stationGen) state.text = err })
    }

    private fun stationInfo() {
        val s = stations.getOrNull(stationIndex) ?: return
        val codec = s.optString("codec") + (if (s.optInt("bitrate") > 0) " " + s.optInt("bitrate") + " kbit/s" else "")
        album.text = (if (s.optBoolean("fav") || favs.contains(s.optString("uuid"))) "★ " else "") +
            listOf(s.optString("country"), codec.trim(), "${stationIndex + 1} / ${stations.size}").filter { it.isNotEmpty() }.joinToString(" · ")
    }

    /** favourites changed on this screen (green), on top of the "fav" flag of the list */
    private val favs = HashSet<String>()

    private fun toggleFav() {
        val s = stations.getOrNull(stationIndex) ?: return
        val uuid = s.optString("uuid")
        val on = !(s.optBoolean("fav") || favs.contains(uuid))
        Box.get("/e2tvplayer/radio/fav", mapOf("uuid" to uuid, "on" to if (on) "1" else "0"), ok = { r ->
            if (r.has("error")) { state.text = r.optString("error"); return@get }
            s.put("fav", on)
            if (on) favs.add(uuid) else favs.remove(uuid)
            stationInfo()
            android.widget.Toast.makeText(this, (if (on) T("Added to favourites: ") else T("Removed from favourites: ")) + s.optString("name"),
                android.widget.Toast.LENGTH_SHORT).show()
        }, fail = { err -> state.text = err })
    }

    private fun showNow(t: String) {
        if (t == nowTitle) return
        nowTitle = t
        artist.text = t
        if (t.isNotEmpty()) {
            val c = java.util.Calendar.getInstance()
            titles.add(0, String.format("%d:%02d  %s", c.get(java.util.Calendar.HOUR_OF_DAY), c.get(java.util.Calendar.MINUTE), t))
            while (titles.size > 8) titles.removeAt(titles.size - 1)
        }
        renderTitles()
    }

    private fun renderTitles() {
        lyrLines.removeAllViews()
        lyrBox.scrollTo(0, 0)
        lyrBox.visibility = if (lyricsHidden) View.GONE else View.VISIBLE
        if (titles.isEmpty()) lyrLines.addView(text(15f, 0xFF4D5A69.toInt()).apply { this.text = T("Waiting for the song title…") })
        for ((i, t) in titles.withIndex()) {
            lyrLines.addView(text(if (i == 0) 19f else 16f, if (i == 0) Color.WHITE else 0xFF6D7A89.toInt()).apply { this.text = t; setPadding(0, dp(3), 0, dp(3)) })
        }
        val tags = stations.getOrNull(stationIndex)?.optJSONArray("tags")
        if (tags != null && tags.length() > 0) {
            lyrLines.addView(text(14f, 0xFF4D5A69.toInt()).apply {
                this.text = (0 until tags.length()).joinToString(", ") { tags.optString(it) }
                setPadding(0, dp(14), 0, 0)
            })
        }
    }

    private fun renderLyrics(textBody: String?) {
        lyrLines.removeAllViews()
        lyrBox.scrollTo(0, 0)
        lyrBox.visibility = if (lyricsHidden) View.GONE else View.VISIBLE
        val l = lrc
        when {
            l != null -> for ((_, s) in l) lyrLines.addView(text(17f, 0xFF6D7A89.toInt()).apply { this.text = s.ifEmpty { " " }; setPadding(0, dp(3), 0, dp(3)) })
            textBody != null -> lyrLines.addView(text(16f, 0xFFC9D1D9.toInt()).apply { this.text = textBody; setLineSpacing(0f, 1.25f) })
            else -> lyrLines.addView(text(15f, 0xFF4D5A69.toInt()).apply { this.text = T("No lyrics") })
        }
    }

    private val ticker = object : Runnable {
        override fun run() { tick(); ui.postDelayed(this, 250) }
    }

    private fun tick() {
        if (!::player.isInitialized) return
        val pos = player.currentPosition / 1000.0
        if (radio) {
            bar.visibility = View.GONE
            time.text = Fmt.time(pos.toLong())
            return
        }
        val dur = player.duration.takeIf { it > 0 }?.div(1000.0) ?: current()?.optDouble("duration") ?: 0.0
        bar.progress = if (dur > 0) (1000 * pos / dur).toInt().coerceIn(0, 1000) else 0
        time.text = Fmt.time(pos.toLong()) + (if (dur > 0) " / " + Fmt.time(dur.toLong()) else "")
        if (lyricsHidden) return
        val l = lrc
        if (l != null) {
            var i = -1
            for (k in l.indices) { if (l[k].first <= pos + 0.2) i = k else break }
            if (i == line) return
            (lyrLines.getChildAt(line) as? TextView)?.apply { setTextColor(0xFF6D7A89.toInt()); setTextSize(TypedValue.COMPLEX_UNIT_SP, 17f) }
            line = i
            (lyrLines.getChildAt(i) as? TextView)?.let { v ->
                v.setTextColor(Color.WHITE)
                v.setTextSize(TypedValue.COMPLEX_UNIT_SP, 20f)
                lyrBox.post { lyrBox.smoothScrollTo(0, maxOf(0, v.top - lyrBox.height / 3)) }
            }
        } else if (plain && dur > 30) {
            val frac = ((pos - 15) / (dur - 45)).coerceIn(0.0, 1.0)
            val range = maxOf(0, lyrLines.height - lyrBox.height)
            lyrBox.scrollTo(0, (frac * range).toInt())
        }
    }

    private fun updateState() {
        if (!::player.isInitialized) return
        if (radio && player.playbackState == Player.STATE_IDLE) return   // keeps an error or "Buffering" of the next station
        state.text = when {
            player.playbackState == Player.STATE_BUFFERING -> T("Buffering…")
            !player.playWhenReady -> T("❚❚ Paused")
            else -> ""
        }
    }

    private fun step(d: Int) {
        if (radio) { playStation(stationIndex + d); return }
        val n = files.size
        player.seekTo(((player.currentMediaItemIndex + d) % n + n) % n, 0)
        player.play()
    }

    override fun dispatchKeyEvent(e: KeyEvent): Boolean {
        val k = e.keyCode
        if (e.action == KeyEvent.ACTION_UP) {
            if (k == KeyEvent.KEYCODE_BACK) { finish(); return true }
            return super.dispatchKeyEvent(e)
        }
        when (k) {
            KeyEvent.KEYCODE_BACK -> return true
            KeyEvent.KEYCODE_MEDIA_STOP -> { finish(); return true }
            KeyEvent.KEYCODE_DPAD_CENTER, KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE,
            KeyEvent.KEYCODE_MEDIA_PLAY, KeyEvent.KEYCODE_MEDIA_PAUSE -> {
                if (e.repeatCount == 0) {
                    player.playWhenReady = if (k == KeyEvent.KEYCODE_MEDIA_PLAY) true else if (k == KeyEvent.KEYCODE_MEDIA_PAUSE) false else !player.playWhenReady
                    updateState()
                }
                return true
            }
            KeyEvent.KEYCODE_DPAD_LEFT -> { if (!radio) player.seekTo(maxOf(0, player.currentPosition - 10000)); return true }
            KeyEvent.KEYCODE_DPAD_RIGHT -> { if (!radio) player.seekTo(player.currentPosition + 10000); return true }
            KeyEvent.KEYCODE_PROG_GREEN -> { if (radio && e.repeatCount == 0) toggleFav(); return true }
            KeyEvent.KEYCODE_DPAD_UP, KeyEvent.KEYCODE_CHANNEL_UP, KeyEvent.KEYCODE_MEDIA_PREVIOUS, KeyEvent.KEYCODE_MEDIA_REWIND -> {
                if (e.repeatCount == 0) step(-1)
                return true
            }
            KeyEvent.KEYCODE_DPAD_DOWN, KeyEvent.KEYCODE_CHANNEL_DOWN, KeyEvent.KEYCODE_MEDIA_NEXT, KeyEvent.KEYCODE_MEDIA_FAST_FORWARD -> {
                if (e.repeatCount == 0) step(1)
                return true
            }
            KeyEvent.KEYCODE_INFO, KeyEvent.KEYCODE_GUIDE, KeyEvent.KEYCODE_PROG_BLUE -> {
                if (e.repeatCount == 0) {
                    lyricsHidden = !lyricsHidden
                    lyrBox.visibility = if (lyricsHidden) View.GONE else View.VISIBLE
                    line = -1
                    if (!radio) tick()
                }
                return true
            }
        }
        return super.dispatchKeyEvent(e)
    }

    override fun onResume() {
        super.onResume()
        Shots.resumed(this)
    }

    override fun onStop() {
        super.onStop()
        // music stops when the app is left (Home): no hidden playback in the background
        if (!isFinishing) finish()
    }

    override fun onDestroy() {
        super.onDestroy()
        Shots.destroyed(this)
        ui.removeCallbacksAndMessages(null)
        if (::player.isInitialized) player.release()
    }
}
