/* SPDX-License-Identifier: GPL-3.0-or-later | Copyright (C) 2026 E2TVPlayer contributors */
/* The OpenWebif JSON API. The Orsay app may make XHR calls to any address. */
var Api = {
	host: '',

	init: function () {
		var def = (typeof BOX_DEFAULT_HOST !== 'undefined') ? BOX_DEFAULT_HOST : '';
		Api.host = Store.get('host', '') || def;
	},

	defaultHost: function () { return (typeof BOX_DEFAULT_HOST !== 'undefined') ? BOX_DEFAULT_HOST : ''; },

	hostname: function () { return Api.host.split(':')[0]; },
	base: function () { return 'http://' + Api.host; },

	get: function (path, params, ok, fail, timeoutMs) {
		var url = Api.base() + path, q = [], k;
		if (params) {
			for (k in params) {
				if (params.hasOwnProperty(k) && params[k] !== undefined && params[k] !== null) {
					q.push(encodeURIComponent(k) + '=' + encodeURIComponent(params[k]));
				}
			}
		}
		if (q.length) { url += (url.indexOf('?') < 0 ? '?' : '&') + q.join('&'); }
		var xhr = new XMLHttpRequest();
		var done = false;
		var timer = setTimeout(function () {
			if (done) { return; }
			done = true;
			try { xhr.abort(); } catch (e) { }
			if (fail) { fail(T('Timeout (') + Api.host + ')'); }
		}, timeoutMs || 15000);
		xhr.onreadystatechange = function () {
			if (xhr.readyState !== 4 || done) { return; }
			done = true;
			clearTimeout(timer);
			if (xhr.status === 200) {
				var data = null;
				try { data = JSON.parse(Api.unent(xhr.responseText)); } catch (e) {
					if (fail) { fail(T('Invalid response from the box')); }
					return;
				}
				if (ok) { ok(data); }
			} else if (xhr.status === 401) {
				if (fail) { fail(T('OpenWebif requires a login - turn it off in the box settings')); }
			} else {
				if (fail) { fail(T('Connection error ') + (xhr.status || '') + ' (' + Api.host + ')'); }
			}
		};
		try {
			xhr.open('GET', url, true);
			xhr.send(null);
		} catch (e) {
			done = true;
			clearTimeout(timer);
			if (fail) { fail(T('Connection failed: ') + e); }
		}
	},

	/* OpenWebif sends some EPG texts with HTML entities (Shorty&#x27;s): decode them before
	   JSON parsing so that the result is still valid JSON. */
	unent: function (t) {
		return String(t || '').replace(/&(#[xX][0-9a-fA-F]+|#[0-9]+|amp|quot|lt|gt|apos);/g, function (m, e) {
			var c;
			if (e === 'amp') { c = '&'; } else if (e === 'quot') { c = '"'; } else if (e === 'lt') { c = '<'; }
			else if (e === 'gt') { c = '>'; } else if (e === 'apos') { c = "'"; }
			else { c = String.fromCharCode(e.charAt(1) === 'x' || e.charAt(1) === 'X' ? parseInt(e.substr(2), 16) : parseInt(e.substr(1), 10)); }
			if (c === '"') { return '\\"'; }
			if (c === '\\') { return '\\\\'; }
			if (c < ' ') { return ' '; }
			return c;
		});
	},

	canDiscover: function () {
		try { return typeof webapis !== 'undefined' && !!webapis.network && !!webapis.network.getIp(); } catch (e) { return false; }
	},

	/* asks /e2tvplayer/info from every address of the local network (x.y.z.1-254) */
	discover: function (done) {
		var ip = '';
		try { ip = webapis.network.getIp(); } catch (e) { ip = ''; }
		var m = /^(\d+\.\d+\.\d+)\.\d+$/.exec(ip || '');
		if (!m) { done([]); return; }
		var prefix = m[1], left = 254, found = [], ids = {}, n;
		var finish = function () {
			left--;
			if (left === 0) {
				found.sort(function (a, b) { return Number(a.split('.')[3]) - Number(b.split('.')[3]); });
				/* a box that answers at two addresses (wired and Wi-Fi) is shown once */
				var seen = {}, out = [], i;
				for (i = 0; i < found.length; i++) {
					if (ids[found[i]] && seen[ids[found[i]]]) { continue; }
					seen[ids[found[i]]] = true;
					out.push(found[i]);
				}
				done(out);
			}
		};
		for (n = 1; n <= 254; n++) {
			(function (h) {
				var x = new XMLHttpRequest(), fin = false;
				var end = function () { if (!fin) { fin = true; finish(); } };
				var t = setTimeout(function () { try { x.abort(); } catch (e) { } end(); }, 2500);
				x.onreadystatechange = function () {
					if (x.readyState !== 4 || fin) { return; }
					clearTimeout(t);
					try {
						var r = JSON.parse(x.responseText);
						if (x.status === 200 && r.app === 'E2TVPlayer') { found.push(h); ids[h] = r.id || ''; }
					} catch (e) { }
					end();
				};
				try { x.open('GET', 'http://' + h + '/e2tvplayer/info', true); x.send(null); } catch (e) { clearTimeout(t); end(); }
			})(prefix + '.' + n);
		}
	},

	deviceInfo: function (ok, fail) { Api.get('/api/deviceinfo', null, ok, fail, 8000); },
	status: function (ok, fail) { Api.get('/api/statusinfo', null, ok, fail, 8000); },

	movies: function (dir, ok, fail) { Api.get('/api/movielist', dir ? { dirname: dir } : null, ok, fail, 30000); },

	deleteMovie: function (sref, ok, fail) { Api.get('/api/moviedelete', { sRef: sref }, ok, fail); },

	bouquets: function (ok, fail) { Api.get('/api/getservices', null, ok, fail); },

	services: function (bref, ok, fail) { Api.get('/api/getservices', { sRef: bref }, ok, fail); },

	epgNow: function (bref, ok, fail) { Api.get('/api/epgnow', { bRef: bref }, ok, fail, 20000); },

	/* timers: list, add by EPG event, delete */
	timerList: function (ok, fail) { Api.get('/api/timerlist', {}, ok, fail, 20000); },
	timerAdd: function (sref, eventid, ok, fail) { Api.get('/api/timeraddbyeventid', { sRef: sref, eventid: eventid, justplay: 0 }, ok, fail, 20000); },
	timerDelete: function (sref, begin, end, ok, fail) { Api.get('/api/timerdelete', { sRef: sref, begin: begin, end: end }, ok, fail, 20000); },

	/* all coming events of one channel */
	epgService: function (sref, ok, fail) { Api.get('/api/epgservice', { sRef: sref }, ok, fail, 20000); },

	epgNext: function (bref, ok, fail) { Api.get('/api/epgnext', { bRef: bref }, ok, fail, 20000); },

	/* DVB subtitles extracted by the box (E2TVPlayer) */
	subs: function (file, key, from, ok, fail) {
		Api.get('/e2tvplayer/subs', { file: file, track: key || null, from: key ? (from || 0) : null }, ok, fail, 20000);
	},

	subImgUrl: function (file, key, n) {
		return Api.base() + '/e2tvplayer/subimg?file=' + encodeURIComponent(file) + '&track=' + encodeURIComponent(key) + '&n=' + n;
	},

	/* live channel through the box relay: the box extracts the subtitles from the same stream */
	liveUrl: function (id, sref) {
		return Api.base() + '/e2tvplayer/live?id=' + encodeURIComponent(id) + '&sref=' + encodeURIComponent(sref);
	},

	liveSubs: function (id, key, from, ok, fail) {
		Api.get('/e2tvplayer/livesubs', { id: id, track: key || null, from: key ? (from || 0) : null }, ok, fail, 8000);
	},

	liveImgUrl: function (id, key, n) {
		return Api.base() + '/e2tvplayer/liveimg?id=' + encodeURIComponent(id) + '&track=' + encodeURIComponent(key) + '&n=' + n;
	},

	/* URL of a recording - the OpenWebif /file supports Range requests, so seeking works */
	fileUrl: function (path) { return Api.base() + '/file?file=' + encodeURIComponent(path); },
	/* music on the box: folders and audio files (no path: the drives), cover pictures, lyrics */
	music: function (path, ok, fail) { Api.get('/e2tvplayer/music', { path: path || '' }, ok, fail, 30000); },
	musicLyrics: function (path, ok, fail) { Api.get('/e2tvplayer/music/lyrics', { path: path }, ok, fail, 15000); },
	/* internet radio (RadioBrowser through the box): lists, favourites, plays, song titles, logos */
	radioHome: function (ok, fail) { Api.get('/e2tvplayer/radio', { lang: I18n.cur() }, ok, fail, 20000); },
	radioStations: function (by, value, remember, name, ok, fail) {
		Api.get('/e2tvplayer/radio', { by: by, value: value, remember: remember ? '1' : '0', name: name || '' }, ok, fail, 20000);
	},
	radioItems: function (list, ok, fail) { Api.get('/e2tvplayer/radio', { list: list }, ok, fail, 20000); },
	radioFav: function (uuid, on, ok, fail) { Api.get('/e2tvplayer/radio/fav', { uuid: uuid, on: on ? '1' : '0' }, ok, fail, 15000); },
	radioPlay: function (uuid, ok, fail) { Api.get('/e2tvplayer/radio/play', { uuid: uuid }, ok, fail, 15000); },
	radioNow: function (uuid, ok, fail) { Api.get('/e2tvplayer/radio/now', { uuid: uuid }, ok, fail, 8000); },
	radioLogoUrl: function (uuid) { return Api.base() + '/e2tvplayer/radio/logo?uuid=' + encodeURIComponent(uuid); },
	musicFileUrl: function (path) { return Api.base() + '/e2tvplayer/music/file?path=' + encodeURIComponent(path); },
	coverUrl: function (path) { return Api.base() + '/e2tvplayer/music/cover?path=' + encodeURIComponent(path); },

	/* live channel from the Enigma2 stream server (port 8001) */
	streamUrl: function (sref) { return 'http://' + Api.hostname() + ':8001/' + sref; }
};
