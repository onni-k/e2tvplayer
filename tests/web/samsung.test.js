const fs=require('fs'), {JSDOM}=require('jsdom');
const W=require('path').resolve(__dirname,'../../enigma2/src/E2TVPlayer/widget')+'/';
let html=fs.readFileSync(W+'index.html','utf8').replace(/<script[^>]*><\/script>/g,'');
const dom=new JSDOM(html,{runScripts:'outside-only',url:'http://localhost/'});
const w=dom.window; Object.defineProperty(w.navigator,'language',{get:()=>process.env.E2LANG||'en-US'}); const log=[];
w.console.log=(...a)=>log.push(a.join(' '));
// Orsay APIs
w.eval(`var Common={API:{Widget:function(){this.sendReadyEvent=function(){};this.blockNavigation=function(){};this.sendReturnEvent=function(){window.__exited='return';};this.sendExitEvent=function(){window.__exited='exit';};},
 TVKeyValue:function(){var k={KEY_RETURN:88,KEY_EXIT:45,KEY_ENTER:29443,KEY_UP:29460,KEY_DOWN:29461,KEY_LEFT:4,KEY_RIGHT:5,KEY_PLAY:71,KEY_PAUSE:74,KEY_STOP:70,KEY_FF:72,KEY_RW:69,KEY_RED:108,KEY_GREEN:20,KEY_YELLOW:21,KEY_BLUE:22,KEY_INFO:31,KEY_CH_UP:68,KEY_CH_DOWN:65,KEY_VOL_UP:7,KEY_VOL_DOWN:11,KEY_MUTE:27,KEY_TOOLS:75,KEY_MENU:262};var d=[17,101,98,6,8,9,10,12,13,14];for(var i=0;i<10;i++)k['KEY_'+i]=d[i];for(var n in k)this[n]=k[n];},
 Plugin:function(){this.unregistKey=function(k){(window.__keys=window.__keys||[]).push('unregist '+k);};this.SetBannerState=function(n){(window.__keys=window.__keys||[]).push('banner '+n);};this.setOnScreenSaver=function(){};this.setOffScreenSaver=function(){};this.registKey=function(){};}}};`);
const calls=[];
const P=w.document.getElementById('pluginPlayer');
['Stop','Pause','Resume','SetDisplayArea'].forEach(m=>P[m]=(...a)=>calls.push(m+' '+a.join(',')));
P.InitPlayer=(u)=>{calls.push('Init '+u);return true}; P.StartPlayback=(s)=>{calls.push('Start '+s);return true};
P.JumpForward=s=>calls.push('JF '+s); P.JumpBackward=s=>calls.push('JB '+s); P.GetDuration=()=>3600000; P.Play=()=>true;
P.GetTotalNumOfStreamID=t=>t===1?2:(t===5?1:0); P.GetStreamLanguageInfo=(t,i)=>t===1?[0x66696e,0x716161][i]:'fin'; P.SetStreamID=(t,i)=>calls.push('SID '+t+','+i);
w.document.getElementById('pluginTVMW').SetMediaSource=()=>{};
// OpenWebif-mock
let timers=[];
const now=Math.floor(Date.now()/1000);
const R={
 '/e2tvplayer/info':{app:'E2TVPlayer',version:'0.1.026',apk:true},
 '/e2tvplayer/music':q=>q.path?{path:'/media/hdd/music',parent:'',cover:true,dirs:[{name:'Live',path:'/media/hdd/music/Live'}],files:[
   {name:'01 One.mp3',path:'/media/hdd/music/01 One.mp3',title:'One',artist:'Band',album:'First',track:1,duration:200,size:4e6,picture:true,lyrics:true},
   {name:'02 Two.flac',path:'/media/hdd/music/02 Two.flac',title:'Two <i>',artist:'Band',album:'First',track:2,duration:180,size:2e7,picture:false,lyrics:false}]}:
   {path:'',parent:null,cover:false,dirs:[{name:'hdd',path:'/media/hdd/music'}],files:[]},
 '/e2tvplayer/radio':q=>q.by?{stations:[{uuid:'u1',name:'Radio One',url:'https://one/stream',logo:true,country:'Finland',codec:'MP3',bitrate:128,tags:['pop','hits'],hls:false,homepage:'https://one.fi/',fav:false},
   {uuid:'u2',name:'Yle Two',url:'https://two/master.m3u8',logo:false,country:'Finland',codec:'AAC',bitrate:96,tags:[],hls:true}]}:
   q.list?{items:[{code:'FI',name:'Finland',count:400},{code:'SE',name:'Sweden',count:300}]}:
   {favs:[],recent:[{uuid:'u9',name:'Old Radio',url:'http://old/',logo:false,country:'Sweden',codec:'MP3',bitrate:64,tags:[]}],region:{kind:'country',code:'FI',name:'Finland'}},
 '/e2tvplayer/radio/play':q=>q.uuid==='u2'?{station:{uuid:'u2',name:'Yle Two',hls:true,logo:false,country:'Finland',codec:'AAC',bitrate:96,tags:[]},url:'https://two/master.m3u8',relay:'/e2tvplayer/radio/stream?uuid=u2&f=.aac'}:
   {station:{uuid:q.uuid,name:'Radio One',logo:true,country:'Finland',codec:'MP3',bitrate:128,tags:['pop','hits']},url:'https://one/stream',relay:'/e2tvplayer/radio/stream?uuid='+q.uuid+'&f=.mp3'},
 '/e2tvplayer/radio/fav':q=>({uuid:q.uuid,fav:q.on==='1'}),
 '/e2tvplayer/radio/now':{title:'Artist - Song',time:1},
 '/e2tvplayer/music/lyrics':{type:'lrc',lines:[[0,'Intro'],[10,'First line'],[20,'Second line']]},
 '/api/deviceinfo':{brand:'Vu+',model:'Uno 4K SE',boxtype:'vuuno4kse'},
 '/api/statusinfo':{currservice_station:'Yle TV1',currservice_name:'News',isRecording:'true',inStandby:'false'},
 '/api/movielist':q=>q.dirname&&q.dirname.indexOf('Series')>0?{directory:'/media/hdd/movie/Series/',bookmarks:[],movies:[{filename:'/media/hdd/movie/Series/a.ts',eventname:'Series episode 1',servicename:'MTV3',recordingtime:now-9000,length:'45:00',filesize:2e9,serviceref:'1:0:0:0:0:0:0:0:0:0:/media/hdd/movie/Series/a.ts'}]}:
   {directory:'/media/hdd/movie/',bookmarks:['Series','.Trash'],movies:[
    {filename:'/media/hdd/movie/x y.ts',eventname:'Movie <b>',description:'Short',descriptionExtended:'Long description. How will Laura do?actor: Rose Nieminenactor: Mikko Heinodirector: X Y',servicename:'Yle TV2',recordingtime:now-3600,length:'1:40:00',filesize:5e9,filesize_readable:'4,7 GB',serviceref:'1:0:0:0:0:0:0:0:0:0:/media/hdd/movie/x y.ts'},
    {filename:'/media/hdd/movie/b.ts',eventname:'Morning TV',servicename:'MTV3',recordingtime:now-90000,length:'',filesize:1e8,serviceref:'1:0:0:0:0:0:0:0:0:0:/media/hdd/movie/b.ts'}]},
 '/api/epgnext':{events:[{sref:'1:0:19:11:1:20F6:EEEE0000:0:0:0:',title:'Weather',begin_timestamp:now+1200,duration_sec:300}]},
 '/api/moviedelete':{result:true,message:'ok'},
 '/api/getservices':q=>q.sRef?{services:[{servicereference:'1:64:1:0:0:0:0:0:0:0:',servicename:'--- HD ---'},{servicereference:'1:0:19:11:1:20F6:EEEE0000:0:0:0:',servicename:'Yle TV1'},{servicereference:'1:0:19:12:1:20F6:EEEE0000:0:0:0:',servicename:'Yle TV2'}]}:{services:[{servicereference:'1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "userbouquet.fav.tv"',servicename:'Suosikit'},{servicereference:'b2',servicename:'Kaikki'}]},
 '/api/epgservice':q=>q.sRef.indexOf(':11:')>0?{events:[{id:101,title:'News',begin_timestamp:now-600,duration_sec:1800,shortdesc:'Daily news',longdesc:'The news of the day.'},{id:102,title:'Weather',begin_timestamp:now+1200,duration_sec:600,shortdesc:'',longdesc:'Rain.'},{id:103,title:'Late film',begin_timestamp:now+1800,duration_sec:5400,longdesc:'A film.'}]}:{events:[{id:201,title:'Sports',begin_timestamp:now-1200,duration_sec:7200,longdesc:'Football.'}]},
 '/api/timerlist':()=>({timers:timers.slice()}),
 '/api/timeraddbyeventid':q=>{timers.push({serviceref:q.sRef,begin:now+1200-120,end:now+1800+300,eit:Number(q.eventid),name:'Weather'});return {result:true,message:'Timer added'};},
 '/api/timerdelete':q=>{timers=timers.filter(t=>String(t.begin)!==q.begin);return {result:true,message:'Timer deleted'};},
 '/api/epgnow':{events:[{sref:'1:0:19:11:1:20F6:EEEE0000:0:0:0:',title:'News',begin_timestamp:now-600,duration_sec:1800,shortdesc:'Daily news'}]}
};
const urls=[];
w.XMLHttpRequest=function(){this.readyState=0;};
w.XMLHttpRequest.prototype.open=function(m,u){this.u=u;urls.push(u)};
w.XMLHttpRequest.prototype.abort=function(){};
w.XMLHttpRequest.prototype.send=function(){const x=this;const url=new URL(x.u);const q=Object.fromEntries(url.searchParams);let r=R[url.pathname];if(typeof r=='function')r=r(q);
 x.readyState=4;x.status=r?200:404;x.responseText=JSON.stringify(r||{});x.onreadystatechange();};
w.eval(`var BOX_DEFAULT_HOST="192.168.1.10";var BOX_PLUGIN_VERSION="test";`);
for(const f of ['util','api','listview','player','subs','views','main']) w.eval(fs.readFileSync(W+'js/'+f+'.js','utf8'));
w.App.onLoad();
const $=id=>w.document.getElementById(id);
const key=c=>w.App.keyDown({keyCode:c});
const K=w.tvKey; const txt=id=>$(id).textContent.replace(/\s+/g,' ').trim();
const check=(c,m)=>{if(!c){console.log('FAIL',m);process.exitCode=1}else console.log('ok  ',m)};
check(w.App.view==='epg' && $('epg').style.display!=='none','start view: the guide');
w.App.go('movies');
{const h=urls.find(u=>u.includes('/e2tvplayer/log?'));check(h&&decodeURIComponent(h).includes('start platform=orsay')&&decodeURIComponent(h).includes('nav=en-US'),'start-up entry in the box log: '+(h?decodeURIComponent(h).slice(0,120):'-'));}
check($('list').querySelectorAll('.row').length===3,'root: folder + 2 recordings (.Trash hidden)');
check(txt('nowbar').includes('RECORDING') && txt('nowbar').includes('Vu+ Uno 4K SE 192.168.1.10'),'status bar with the box name: '+txt('nowbar'));
check(!w.App.update,'no update notice for a dev build');
check(w.U.newer('0.1.026','0.1.025') && w.U.newer('0.2','0.1.99') && !w.U.newer('0.1.025','0.1.025') && !w.U.newer('0.1.024','0.1.025') && !w.U.newer('ci','0.1.0'),'version comparison');
w.BOX_PLUGIN_VERSION='0.1.025'; w.App.checkUpdate();
check(txt('toast').includes('New version 0.1.026 on the box: update with User App Sync') && txt('nowbar').includes('New version 0.1.026'),'Orsay: newer box version announced: '+txt('nowbar'));
w.App.update=''; w.BOX_PLUGIN_VERSION='dev'; w.App.refreshStatus();
check(txt('crumb').includes('(2)'),'path: '+txt('crumb'));
key(K.KEY_DOWN); check(txt('d-title')==='Movie <b>','details + escaped title');
check(txt('d-desc').includes('Long description'),'description');
key(K.KEY_UP); key(K.KEY_ENTER); check(txt('crumb').includes('Series'),'into the folder: '+txt('crumb'));
check($('list').querySelectorAll('.row').length===2,'up row + episode');
key(K.KEY_RETURN); check(!w.__exited && txt('crumb').startsWith('Recordings ('),'RETURN = up');
check(w.Browser.list.current().type==='dir','selection back on the folder');
key(K.KEY_DOWN); key(K.KEY_ENTER); check(w.Player.active,'playback started');
check(calls.some(c=>c==='Init http://192.168.1.10/file?file=%2Fmedia%2Fhdd%2Fmovie%2Fx%20y.ts'),'URL encoded');
w.Player.onBufDone(); w.Player.onInfo(); w.Player.onTime(600000);
key(K.KEY_RIGHT); check(calls.includes('JF 15'),'skip forward 15 s');
key(K.KEY_DOWN); check(calls.includes('JB 300'),'skip back 5 min');
w.Player.onTime(1200000); key(K.KEY_ENTER); check(w.Player.paused,'pause');
key(K.KEY_RETURN); check(!w.Player.active && w.document.body.className==='','stop');
check(w.Store.getPos('/media/hdd/movie/x y.ts')===1200,'position saved: '+w.Store.getPos('/media/hdd/movie/x y.ts'));
check($('list').querySelector('.sel .bar'),'progress bar shown');
key(K.KEY_ENTER); check(w.Dialog.isOpen && txt('dlg-buttons').includes('20:00'),'resume dialog: '+txt('dlg-buttons'));
key(K.KEY_ENTER); check(calls.includes('Start 1195'),'resumed from the position');
key(K.KEY_STOP);
// PTS offset
w.Player.play({title:'t',url:'u',key:'k2',length:100},0); w.Player.onTime(36000000); check(w.Player.pos===0,'PTS offset corrected'); w.Player.onTime(36010000); check(w.Player.pos===10,'time runs'); key(K.KEY_RETURN);
// delete
key(K.KEY_DOWN); const before=$('list').querySelectorAll('.row').length;
key(K.KEY_RED); key(K.KEY_RIGHT); key(K.KEY_ENTER);
check($('list').querySelectorAll('.row').length===before-1 && urls.some(u=>u.includes('moviedelete')),'delete');
key(K.KEY_GREEN); check(txt('crumb').includes('A–Z'),'sort order changed');
// channels
key(K.KEY_YELLOW); check(w.App.view==='music' && txt('list').includes('hdd'),'recordings: yellow -> music');
key(K.KEY_YELLOW); check(txt('crumb')==='Channels' && $('list').querySelectorAll('.row').length===2,'music: yellow -> channels, the bouquet list');
key(K.KEY_ENTER); check($('list').querySelectorAll('.row').length===2,'marker filtered out');
check(txt('list').includes('News'),'EPG now: '+txt('list'));
key(K.KEY_ENTER); check(calls.some(c=>/^Init http:\/\/192\.168\.1\.10\/e2tvplayer\/live\?id=tv\d+&sref=1%3A0%3A19%3A11%3A1%3A20F6%3AEEEE0000%3A0%3A0%3A0%3A$/.test(c)),'live stream');
key(K.KEY_CH_DOWN); check(calls.some(c=>c.includes('sref=1%3A0%3A19%3A12')),'channel change');
{ const n0=calls.length; key(K.KEY_1);
  check(txt('toast').includes('1 Yle TV1') && w.Views.channels.numTimer,'number key shows the channel: '+txt('toast'));
  w.clearTimeout(w.Views.channels.numTimer); w.Views.channels.numGo();
  check(calls.slice(n0).some(c=>c.includes('sref=1%3A0%3A19%3A11')),'number key changes the channel');
  key(K.KEY_9); check(txt('toast').includes('9 –'),'no channel 9'); w.clearTimeout(w.Views.channels.numTimer); w.Views.channels.numGo();
  check(!calls.slice(n0).some(c=>c.includes('sref=1%3A0%3A19%3A12')),'no change for a missing number'); }
{ const z=w.Views.channels.zap, d=[]; w.Views.channels.zap=x=>{d.push(x)};
  key(K.KEY_UP); key(K.KEY_CH_UP); key(K.KEY_DOWN); key(K.KEY_CH_DOWN);
  check(d.join()==='1,1,-1,-1','default: up and CH+ = next channel: '+d.join());
  w.Store.set('p_liveArrows','normal'); d.length=0;
  key(K.KEY_UP); key(K.KEY_CH_UP); key(K.KEY_DOWN); key(K.KEY_CH_DOWN);
  check(d.join()==='-1,-1,1,1','normal: up and CH+ = previous channel: '+d.join());
  w.Store.set('p_liveArrows',''); w.Views.channels.zap=z; }
key(K.KEY_RETURN); key(K.KEY_RETURN); check(txt('crumb')==='Channels','back to bouquets'); key(K.KEY_RETURN);
check(txt('crumb').startsWith('Recordings'),'back to recordings');
// programme guide: yellow cycles guide -> radio -> recordings -> music -> channels -> guide
// TOOLS in the lists: language and the audio/subtitle preferences
key(K.KEY_TOOLS);
check(txt('tr-rows').includes('Audio◀ automatic ▶') && txt('tr-rows').includes('1st choice◀ original ▶') && txt('tr-rows').includes('2nd choice◀ English ▶'),'TOOLS in the list: audio preferences: '+txt('tr-rows'));
key(K.KEY_DOWN); key(K.KEY_RIGHT);
check(txt('tr-rows').includes('Audio◀ as last time ▶') && !txt('tr-rows').includes('original'),'audio: as last time hides the choices');
key(K.KEY_LEFT); key(K.KEY_DOWN); key(K.KEY_DOWN); key(K.KEY_DOWN); key(K.KEY_DOWN); key(K.KEY_RIGHT);
check(w.Store.get('p_sub1')==='fi','subtitles 1st choice changed: '+w.Store.get('p_sub1'));
check($('tracks').className==='compact' && $('tr-rows').querySelectorAll('.tr-row').length===6 && txt('tr-rows').startsWith('▲') && txt('tr-rows').endsWith('▼'),'TOOLS: 10 rows shown 6 at a time, ▲▼ for the rest: '+txt('tr-rows'));
key(K.KEY_DOWN); key(K.KEY_DOWN); key(K.KEY_DOWN); key(K.KEY_DOWN);
check(txt('tr-rows').includes('Live TV ▲▼ CH+/−◀ ▲ next channel ▶') && txt('tr-rows').includes('Start view◀ Guide ▶') && txt('tr-rows').includes('Screenshot') && !txt('tr-rows').endsWith('▼') && $('tr-rows').querySelector('.sel').textContent.includes('Screenshot'),'TOOLS: the window follows the selection to the last row: '+txt('tr-rows'));
w.Store.set('p_sub1',''); key(K.KEY_RETURN);
key(K.KEY_YELLOW); key(K.KEY_YELLOW); key(K.KEY_YELLOW);
check(w.App.view==='epg' && $('epg').style.display==='block' && $('browser').style.display==='none','guide opened with the yellow key');
check(txt('crumb')==='Programme guide › Suosikit' && $('epg-grid').querySelectorAll('.epg-ch').length===2,'guide: bouquet and channels: '+txt('crumb'));
check(urls.some(u=>u.includes('/api/epgservice?sRef=1%3A0%3A19%3A11')),'guide: channel events loaded');
check(txt('epg-i-title')==='News' && $('epg-grid').querySelector('.epg-ev.sel.now'),'guide: the running programme selected: '+txt('epg-i-title')+' / '+$('epg-grid').innerHTML.slice(0,400));
check($('epg-grid').querySelector('.epg-nowline'),'guide: now line');
key(K.KEY_RIGHT); check(txt('epg-i-title')==='Weather','guide: right = next programme: '+txt('epg-i-title'));
key(K.KEY_RED); check(calls.concat(urls).some(u=>u.includes('/api/timeraddbyeventid')&&u.includes('eventid=102')),'guide: red adds a timer for the event');
check($('epg-grid').querySelector('.epg-ev.sel.rec') && txt('epg-i-meta').includes('Timer set'),'guide: timer marked: '+txt('epg-i-meta'));
key(K.KEY_RED); check(calls.concat(urls).some(u=>u.includes('/api/timerdelete')) && !$('epg-grid').querySelector('.epg-ev.rec'),'guide: red again deletes the timer');
key(K.KEY_ENTER); check(w.Dialog.isOpen && txt('dlg-title')==='Weather' && !txt('dlg-text').includes('<br') && $('dlg-text').querySelectorAll('br').length===2,'guide: OK on a coming programme shows its info, line breaks as breaks: '+txt('dlg-text'));
key(K.KEY_RETURN); key(K.KEY_LEFT); check(txt('epg-i-title')==='News','guide: left = previous');
key(K.KEY_DOWN); check(txt('epg-i-title')==='Sports' && txt('epg-i-meta').startsWith('Yle TV2'),'guide: down = next channel');
key(K.KEY_FF); check(w.Views.epg.t0>=w.Views.epg.floor30(now)+7200,'guide: FF = +2 h');
key(K.KEY_RW); key(K.KEY_RW); check(w.Views.epg.t0===w.Views.epg.floor30(now),'guide: RW stops at now');
w.Views.channels.now={}; w.Views.channels.next={}; w.Views.channels.bouquet=null;  // as if the bouquet was never opened in the channel list
key(K.KEY_UP); key(K.KEY_ENTER); check(w.Player.active && calls.some(c=>c.includes('live?')&&c.includes('sref=1%3A0%3A19%3A11')),'guide: OK on the running programme plays the channel');
{ const n0=calls.length; w.Player.pos=0; w.Player.fail('net');
  check(calls.slice(n0).some(c=>c.startsWith('Init ')&&c.includes(':8001/')),'relay failed: direct playback');
  const n1=calls.length; w.Views.channels.zap(1);
  check(calls.slice(n1).some(c=>c.startsWith('Init ')&&c.includes('/e2tvplayer/live?')),'after a relay failure the next channel tries the relay again'); w.Views.channels.zap(-1); }
key(K.KEY_INFO); check(txt('i-title')==='News' && txt('i-meta').includes('remaining'),'guide -> live: INFO shows the running programme: '+txt('i-title'));
key(K.KEY_INFO);
key(K.KEY_ENTER); check($('info').style.display==='block','live: OK shows the programme info');
key(K.KEY_ENTER); check($('info').style.display!=='block' && $('osd').style.display!=='block','live: a second OK hides the info and the bar');
w.Views.channels.zap(1);
key(K.KEY_RETURN); check(!w.Player.active && w.App.view==='epg' && $('epg').style.display==='block' && w.Views.epg.row===1 && txt('epg-i-meta').startsWith('Yle TV2'),'guide: back to the guide on the channel watched last: '+txt('epg-i-meta'));
key(K.KEY_UP);
key(K.KEY_YELLOW); check(w.App.view==='radio' && txt('list').includes('Favourites') && txt('list').includes('Recently played') && txt('list').includes('Finland') && txt('list').includes('Countries'),'guide: yellow -> radio home: '+txt('list'));
// radio
calls.length=0; key(K.KEY_DOWN); key(K.KEY_ENTER); check(txt('list').includes('Old Radio') && txt('crumb').includes('Recently played'),'radio: recently played');
key(K.KEY_RETURN); key(K.KEY_DOWN); key(K.KEY_ENTER);
check(txt('crumb').includes('Radio › Finland') && txt('list').includes('Radio One') && txt('list').includes('Yle Two') && urls.some(c=>c.includes('/e2tvplayer/radio?by=country&value=FI&remember=0')),'radio: the stations of the region');
check($('d-desc').innerHTML.includes('radio/logo?uuid=u1') && txt('d-meta').includes('pop, hits') && txt('d-meta').includes('MP3 128 kbit/s'),'radio: details with the logo and tags: '+txt('d-meta'));
key(K.KEY_GREEN); check(txt('toast').includes('Added to favourites: Radio One') && txt('list').includes('★') && urls.some(c=>c.includes('/radio/fav?uuid=u1&on=1')),'radio: green adds a favourite');
{ const n0=calls.length; key(K.KEY_ENTER);
  check(calls.slice(n0).some(c=>c==='Init http://192.168.1.10/e2tvplayer/radio/stream?uuid=u1&f=.mp3') && w.Player.item.radio,'radio: OK plays the station through the box relay');
  check(['TVMW','NNAVI'].every(p=>(w.document.getElementById('pluginObject'+(p==='TVMW'?'TVMW':'NNavi'))||{}).getAttribute('classid')==='clsid:SAMSUNG-INFOLINK-'+p),'Orsay: the plugin objects Common/API/Plugin.js uses for the keys (pluginObjectTVMW, pluginObjectNNavi)');
  check(['unregist 7','unregist 11','unregist 27','banner 1'].every(k=>w.__keys.slice(-4).includes(k)),'radio: volume and mute keys left to the TV when playback starts: '+w.__keys.slice(-4));
  check($('music').style.display==='block' && txt('m-title')==='Radio One' && txt('m-album').includes('★') && txt('m-album').includes('1 / 2') && $('m-bar').style.display==='none','radio: the playing screen: '+txt('m-album'));
  check(txt('m-lines').includes('Waiting for the song title'),'radio: waiting for the title');
  w.Music.pollNow(); check(txt('m-artist')==='Artist - Song' && txt('m-lines').includes('Artist - Song'),'radio: the song title from the box');
  key(K.KEY_GREEN); check(!txt('m-album').includes('★') && txt('toast').includes('Removed from favourites'),'radio: green while playing removes the favourite');
  const n1=calls.length; key(K.KEY_DOWN);
  check(calls.slice(n1).some(c=>c==='Init http://192.168.1.10/e2tvplayer/radio/stream?uuid=u2&f=.aac') && txt('m-title')==='Yle Two' && txt('m-lines').includes('Waiting for the song title'),'radio: ▼ next station, HLS through the box relay (Orsay cannot play HLS radio)');
  key(K.KEY_RETURN); check(!w.Player.active && $('music').style.display==='none' && w.App.view==='radio' && w.Browser.list.current().title==='Yle Two','radio: RETURN back to the list on the station'); }
key(K.KEY_RETURN); check(w.Browser.list.current().title==='Finland','radio: back on the row left'); key(K.KEY_DOWN); key(K.KEY_ENTER); check(txt('list').includes('Sweden') && txt('list').includes('400') && txt('crumb').includes('Countries'),'radio: countries');
key(K.KEY_DOWN); key(K.KEY_ENTER); check(urls.some(c=>c.includes('by=country&value=SE&remember=1&name=Sweden')) && txt('crumb').includes('Radio › Sweden'),'radio: a country chosen is remembered');
key(K.KEY_RETURN); key(K.KEY_RETURN); check(w.App.view==='radio' && txt('list').includes('Favourites'),'radio: back to the start');
key(K.KEY_YELLOW); check(w.App.view==='movies' && $('browser').style.display==='block','radio: yellow -> recordings');
key(K.KEY_YELLOW); check(w.App.view==='music' && $('browser').style.display==='block' && txt('list').includes('hdd'),'recordings: yellow -> music, the drives: '+txt('list'));
// music
key(K.KEY_ENTER); check(txt('crumb').includes('Music › hdd › music') && txt('list').includes('One') && txt('list').includes('Live') && txt('list').includes('Two <i>') && txt('list').includes('3:20'),'music: folder with sub-folder and tracks: '+txt('list'));
check(w.Store.get('musicPath')==='/media/hdd/music','music: the folder is remembered');
key(K.KEY_DOWN); key(K.KEY_DOWN); check($('d-desc').innerHTML.includes('music/cover?path=%2Fmedia%2Fhdd%2Fmusic%2F01%20One.mp3') && txt('d-meta').includes('Band') && txt('d-meta').includes('lyrics'),'music: details with the cover and lyrics mark: '+txt('d-meta'));
{ const n0=calls.length; key(K.KEY_ENTER);
  check(calls.slice(n0).some(c=>c==='Init http://192.168.1.10/e2tvplayer/music/file?path=%2Fmedia%2Fhdd%2Fmusic%2F01%20One.mp3') && w.Player.item.music,'music: OK plays the file from the box');
  check($('music').style.display==='block' && txt('m-title')==='One' && txt('m-artist')==='Band' && txt('m-album').includes('1 / 2') && w.Music.coverUrl.includes('music/cover?path='),'music: the playing screen: '+txt('m-album'));
  check($('m-lines').querySelectorAll('.m-l').length===3,'music: timed lyrics loaded');
  w.Player.onTime(12000); w.Music.tick(12);
  check($('m-l1').className==='m-l cur' && $('m-l0').className==='m-l','music: the lyrics follow the song');
  check($('osd').style.display!=='block' && txt('m-time').startsWith('0:12 / '),'music: own progress, no video bar: '+txt('m-time'));
  key(K.KEY_INFO); check($('m-lyrics').style.display==='none','music: INFO hides the lyrics'); key(K.KEY_INFO);
  const n1=calls.length; key(K.KEY_DOWN);
  check(calls.slice(n1).some(c=>c.includes('02%20Two.flac')) && txt('m-title')==='Two <i>' && txt('m-lines').includes('No lyrics'),'music: ▼ next track (no lyrics)');
  const n2=calls.length; w.Player.onEnd();
  check(!w.Player.active && $('music').style.display==='none' && w.App.view==='music' && w.Browser.list.current().title==='Two <i>','music: the folder played to the end, back on the last track');
  key(K.KEY_UP); key(K.KEY_ENTER); w.Player.onEnd();
  check(w.Player.active && txt('m-title')==='Two <i>','music: the next track starts at the end of a track');
  key(K.KEY_RETURN); check(!w.Player.active && $('music').style.display==='none','music: RETURN stops'); }
key(K.KEY_RETURN); check(txt('list').includes('hdd') && !txt('list').includes('One'),'music: RETURN goes up to the drives');
key(K.KEY_YELLOW); check(w.App.view==='channels' && txt('crumb').startsWith('Channels'),'music: yellow -> channels: '+txt('crumb'));
key(K.KEY_RETURN); if (w.App.view==='channels') key(K.KEY_RETURN); check(w.App.view==='movies','channels: RETURN -> recordings');
// settings
key(K.KEY_BLUE); check($('settings').style.display==='block','settings');
key(K.KEY_1);key(K.KEY_0);key(K.KEY_0); key(K.KEY_RIGHT);key(K.KEY_RIGHT);key(K.KEY_RIGHT);
key(K.KEY_8);key(K.KEY_0);key(K.KEY_8);key(K.KEY_0);
check(w.Views.settings.value()==='100.168.1.10:8080','IP editor: '+w.Views.settings.value());
key(K.KEY_RED); check(w.Views.settings.value()==='192.168.1.10','reset to default');
key(K.KEY_ENTER); check(txt('crumb').startsWith('Recordings'),'save + return');
key(K.KEY_RETURN); check(!w.__exited && w.Dialog.isOpen && txt('dlg-title').includes('Quit'),'RETURN at the root asks');
key(K.KEY_RIGHT); key(K.KEY_ENTER); check(!w.__exited && !w.Dialog.isOpen,'No = continue');
// EXIT from playback -> list, from the list -> dialog, EXIT in the dialog -> quit to TV
w.Views.movies.render(w.Browser.list.items.findIndex(i=>i.type==='movie')); key(K.KEY_ENTER); if(w.Dialog.isOpen) key(K.KEY_ENTER); check(w.Player.active,'playback for the EXIT test');
key(K.KEY_EXIT); check(!w.Player.active && !w.Dialog.isOpen && !w.__exited,'EXIT from playback returns to the list');
key(K.KEY_EXIT); check(w.Dialog.isOpen && !w.__exited,'EXIT in the list asks');
key(K.KEY_RETURN); check(!w.Dialog.isOpen && !w.__exited,'RETURN cancels the dialog');
key(K.KEY_EXIT); key(K.KEY_ENTER); check(w.__exited==='exit','Yes quits to TV');
w.__exited=false; key(K.KEY_EXIT); key(K.KEY_EXIT); check(w.__exited==='exit','EXIT twice quits');
w.__exited=false; key(K.KEY_RETURN); key(K.KEY_ENTER); check(w.__exited==='return','RETURN+Yes returns to the Smart Hub');

// --- 0.1.001 ---
check(w.document.body.style.zoom==='0.8','auto scaling 1024 px -> 0.8 ('+w.document.body.style.zoom+')');
w.Views.movies.render(w.Browser.list.items.findIndex(i=>i.title==='Movie <b>'));
const dd=$('d-desc').textContent; check(dd.includes('Cast: Rose Nieminen, Mikko Heino') && dd.includes('Director: X Y') && !dd.includes('actor'),'cast formatted: '+JSON.stringify(dd));
key(K.KEY_ENTER); if(w.Dialog.isOpen) key(K.KEY_ENTER); w.Player.onInfo(); w.Player.onBufDone();
key(K.KEY_INFO); check($('info').style.display==='block' && txt('i-desc').includes('Cast'),'INFO panel: '+txt('i-meta'));
key(K.KEY_RETURN); check(w.Player.active && $('info').style.display==='none','RETURN closes INFO, playback continues');
key(K.KEY_TOOLS); check($('tracks').style.display==='block','TOOLS opens the track menu');
check(calls.includes('SID 1,1') && txt('tr-rows').includes('original (qaa)') && txt('tr-diag').includes('audio=2'),'audio preference: original picked automatically: '+txt('tr-rows')+' | '+txt('tr-diag'));
key(K.KEY_RIGHT);check(calls.includes('SID 1,0') && txt('tr-rows').includes('Finnish (fin)'),'audio track changed by hand');
key(K.KEY_DOWN); key(K.KEY_RIGHT); check(calls.includes('SID 5,0'),'subtitles on');
w.Player.onSubtitle('Hello<br>world'); check($('subs').style.display==='block' && $('subs').innerHTML.includes('<br>'),'text subtitle drawn');
key(K.KEY_RIGHT); check(calls.includes('SID 5,-1') && $('subs').style.display==='none','subtitles off');
key(K.KEY_RETURN); check($('tracks').style.display==='none' && w.Player.active,'menu closed');
key(K.KEY_MENU); check($('tracks').style.display==='none','MENU stays with the TV');
key(K.KEY_RETURN); check(!w.Player.active,'playback stopped');
// live info
key(K.KEY_YELLOW); key(K.KEY_YELLOW); if(txt('crumb')==='Channels') key(K.KEY_ENTER); key(K.KEY_UP); key(K.KEY_DOWN);
while(w.Browser.list.current().s.servicename!=='Yle TV1') key(K.KEY_DOWN);
key(K.KEY_ENTER); key(K.KEY_INFO);
check(txt('i-title')==='News' && txt('i-next').includes('Next') && txt('osd-time').startsWith('LIVE '),'live INFO: '+txt('i-meta')+' / '+txt('i-next'));
key(K.KEY_RETURN); key(K.KEY_RETURN); key(K.KEY_RETURN); key(K.KEY_RETURN);
// settings: screen size
key(K.KEY_BLUE); key(K.KEY_GREEN); check(w.Screen.mode()==='1280' && w.document.body.style.zoom==='','1280 mode'); key(K.KEY_GREEN);
check(w.document.body.style.zoom==='0.75' && txt('s-info').includes('960'),'960 mode: '+txt('s-info'));
key(K.KEY_GREEN); key(K.KEY_RETURN);
const errs=log.filter(l=>/error|failed/i.test(l)); check(!errs.length,'no error log '+errs.join('|'));

process.exit(process.exitCode||0);
