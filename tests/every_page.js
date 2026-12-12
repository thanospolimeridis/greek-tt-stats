'use strict';
// Draws every page of the build that scripts/build.py has just made, once and in memory, and fails
// when one of them has a fault. tests/smoke.js checks how the pages behave, on samples; this file
// checks that no single record breaks its own page. scripts/check_all.sh runs it with the other
// suites, so GitHub runs it on every push and the weekly update, which waits for those checks,
// does not publish a refresh that breaks a page.
//
// Both published forms are drawn: the hosted page (dist/index.html), which reads each page's
// results from dist/records, and the portable page (index.html, published as offline.html), which
// carries everything. The walk starts from the fixed pages and from every competition, club and
// athlete the page lists, in Greek, and follows the links to pages it has not drawn yet (a
// season's records, say). English is drawn for a sample (one page in SAMPLE), because the
// language changes the words and not the records.
//
// A page is an address in the view it opens with. What a visitor reaches by a choice on the page
// is not drawn: the other tabs of a competition, the other categories and the past lists of the
// rankings (their files are only checked to be there), a club's other seasons, a search, a filter.
//
// Comparisons are the exception (#h2h/<athlete>/<athlete>, #curves/<athlete>/...). Each links to
// further comparisons, pair after pair, so they cannot all be drawn; and an athlete the archive
// does not hold leaves such a page empty, not "not found". A link to one is therefore checked by
// its address: every athlete in it must exist. One in COMPARED of them is drawn, and one in
// COMPARED of those that the drawn ones link to, and no further.
//
// A page has a fault when
//   - drawing it throws an error;
//   - it comes out as the "not found" page, or another page links to one that does, or to a
//     comparison with an athlete the archive does not hold;
//   - it is still loading at the end, or its results could not be loaded;
//   - it does not have exactly one top-level heading (h1);
//   - its markup holds a value the code never filled in: undefined, NaN, null, [object Object] or
//     Invalid Date, unless that word is part of the archive's own text (a name, say);
//   - it asks for a file the build does not have, or for anything outside the build.
//
// Nothing is fetched from the network and nothing is written. Each form is walked in a process of
// its own, with a memory limit and a time limit, so that a page that hangs or a build that has
// grown too large ends as a failure with a message, not as a run that never finishes.
//   node tests/every_page.js                 after scripts/import_csv.py and scripts/build.py
//   GREEK_TT_TEST_TODAY=2099-01-01 node tests/every_page.js      as if on another day
const fs=require('fs');
const path=require('path');
const vm=require('vm');
const assert=require('assert');
const {spawn}=require('child_process');

const root=path.join(__dirname,'..');
const FORMS={hosted:'dist/index.html',portable:'index.html'};
const FIXED=['home','events','players','clubs','rankings','h2h','curves','records','about','feedback'];
const SAMPLE=7;        // English: the fixed pages and every seventh of the others
const COMPARISONS=['h2h','curves'];
const COMPARED=10;     // comparisons: every tenth is drawn, the others are checked by address
const HEAP_MB=3072;    // limit of each walk's own objects (at 1.20.0 they take under 800 MB)
const MINUTES=15;      // time limit of each walk (at 1.20.0: one minute on a laptop, two on GitHub's runner)
// Drawing a page leaves memory behind that is given back only when the engine collects what it
// no longer needs, and a walk whose own objects stay small is seldom made to: at 1.20.0 the
// portable form grew to 26 GB that way, more than a GitHub runner has. So each walk collects
// after every CLEAN pages, which keeps it near 1 GB and costs no time.
const CLEAN=100;
const LISTED=12;       // faults printed for each kind; the count is always the full one
const KINDS={
 error:'A page threw an error while it was drawn',
 missing:'A page the archive lists draws as "not found"',
 link:'A page links to a page that does not exist',
 stuck:'A page stayed on "loading", or its results could not be loaded',
 heading:'A page does not have exactly one top-level heading (h1)',
 value:'A page shows a value that was never filled in',
 file:'A page asked for a file the build does not have',
 outside:'A page asked for something outside the build',
 run:'A form of the build could not be walked to the end',
};
// What the code prints for a value it does not have. The words are also English words, so one
// counts only where the archive's own text does not hold it (see inSource).
const UNFILLED=/\bundefined\b|\bNaN\b|\bnull\b|\[object [A-Za-z]+\]|Invalid Date/g;

const strip=html=>html.replace(/<[^>]*>/g,' ').replace(/\s+/g,' ').trim();
const mainOf=html=>{const open=html.indexOf('<main'),close=html.lastIndexOf('</main>');return open<0||close<open?null:html.slice(open,close);};
// A link's target as the page wrote it, and as one text whatever way its parts were encoded.
const plain=target=>{try{return decodeURIComponent(target);}catch{return target;}};
function hasWord(value,word){
 if(typeof value==='string')return value.includes(word)&&new RegExp(UNFILLED.source).test(value);
 if(Array.isArray(value))return value.some(item=>hasWord(item,word));
 if(value&&typeof value==='object')return Object.keys(value).some(key=>hasWord(value[key],word));
 return false;
}

// What is wrong with one drawn page, and where it links. `tab` says what "not found" looks like
// (tab.notFound) and whether a word is part of the archive's own text (tab.inSource).
function inspect(html,tab){
 const main=mainOf(html);
 if(main===null)return {faults:[['error','the page has no main part']],links:[],excused:[]};
 if(strip(main)===tab.notFound)return {gone:true,faults:[],links:[],excused:[]};
 const faults=[];
 if(main.includes('id="archive-reload"'))faults.push(['stuck','its results could not be loaded']);
 else if(/^<main[^>]*>\s*<div class="white-panel" role="status">/.test(main))faults.push(['stuck','still loading']);
 else{
  const headings=(html.match(/<h1[\s>]/g)||[]).length;
  if(headings!==1)faults.push(['heading',`${headings} top-level headings`]);
 }
 const words=new Set(),excused=[];
 for(const found of html.matchAll(UNFILLED)){
  if(words.has(found[0]))continue;
  words.add(found[0]);
  if(tab.inSource(found[0])){excused.push(found[0]);continue;}
  faults.push(['value',`${found[0]} in: ${html.slice(Math.max(0,found.index-70),found.index+found[0].length+40).replace(/\s+/g,' ')}`]);
 }
 const links=[...html.matchAll(/href="#([^"]*)"/g)].map(found=>found[1].replace(/&amp;/g,'&'));
 return {faults,links,excused};
}

// Draws `seeds`, then every link target that is neither in `known` nor drawn yet. `known` holds
// the pages some walk draws by id, so a sample does not grow into the whole archive. Of the
// comparisons, one in `every` is drawn, when the page that links to it is at most one link away
// from a seed.
async function walk(tab,seeds,known,report,every=COMPARED){
 const seen=new Set(known);
 const queue=seeds.map(route=>({route,from:null,depth:0}));
 for(const item of queue)seen.add(plain(item.route));
 // Far more pages than the seeds can lead to means a kind of link that never ends, as the
 // comparisons would be: say so at once, instead of running until the time limit.
 const most=seeds.length*3+1000;
 let compared=0;
 const fault=(kind,route,detail)=>{
  report.counts[kind]=(report.counts[kind]||0)+1;
  if(report.faults.filter(f=>f.kind===kind).length<LISTED)report.faults.push({kind,form:tab.form,lang:tab.lang,route,detail});
 };
 for(let at=0;at<queue.length;at++){
  const {route,from,depth}=queue[at];
  if(at>most){fault('run',route,`the walk reached more than ${most} pages from ${seeds.length}: a new kind of link leads on without end and has to be checked by its address, as comparisons are (COMPARISONS in tests/every_page.js)`);break;}
  let html;
  try{html=await tab.go(route);}
  catch(error){fault('error',route,String(error&&error.stack||error).split('\n').slice(0,3).join(' | '));continue;}
  report.pages++;
  if(typeof global.gc==='function'&&report.pages%CLEAN===0)global.gc();
  for(const file of tab.missing())fault('file',route,file);
  for(const url of tab.outside())fault('outside',route,url);
  const found=inspect(html,tab);
  if(found.gone){
   if(from===null)fault('missing',route,'');else fault('link',from,`to #${route}`);
   continue;
  }
  for(const [kind,detail] of found.faults)fault(kind,route,detail);
  for(const word of found.excused)report.excused[word]=(report.excused[word]||0)+1;
  report.links+=found.links.length;
  for(const target of found.links){
   const key=plain(target);
   if(seen.has(key))continue;
   seen.add(key);
   const [view,...parts]=target.split('?list=')[0].split('/');
   if(COMPARISONS.includes(view)){
    const unheld=parts.map(plain).filter(part=>part&&part!=='-'&&!tab.athletes.has(part));
    if(unheld.length){fault('link',route,`to #${target} (the archive holds no athlete ${unheld.join(', ')})`);continue;}
    if(depth>1||compared++%every)continue;
   }
   queue.push({route:target,from:route,depth:depth+1});
  }
 }
}

// ---------------------------------------------------------------------------------------------
// The check checks itself first: a made-up site with one page of each fault, and four without.
async function selfCheck(){
 const page=(body,head='<h1>Title</h1>')=>`<header><a href="#home">Home</a></header><main class="container main">${head}${body}</main><footer>v1</footer>`;
 const gone=page('<p>There is no page at this address.</p>','<h1 class="empty-title">Page not found</h1>');
 const pages={
  home:page('<a href="#player/a">A</a> <a href="#records/2020-21">2020-21</a> <a href="#records/2020%2D21">the same season, written another way</a> <a href="#player/b">B</a> <a href="#h2h/a">Compare</a> <a href="#h2h/a/zz">with nobody</a> <a href="#curves/a/b?list=Men">Curves</a> <a href="#h2h/-/old">An id merged into another</a>'),
  // Comparisons: a link is checked by its athletes; drawn from a seed and from the page after it, no further.
  'h2h/a':page('<a href="#h2h/a/b">A v B</a> <a href="#h2h/a/nobody">A v nobody</a>'),
  'curves/a/b?list=Men':page('<svg><path d="M0,1 L4,2"/></svg>'),
  'h2h/-/old':page('one side chosen'),
  'h2h/a/b':page('<a href="#h2h/b/a">B v A</a> <a href="#h2h/b/zz">B v nobody</a>'),
  'h2h/b/a':page('<td>undefined</td> on a comparison two links away from a seed: it is checked by its address and not drawn'),
  'player/a':page('<a href="#home">Home</a><a href="#player/ghost">Ghost</a><a href="#club/x&amp;y">Club</a>'),
  'records/2020-21':page('<table><tr><th>Wins</th><td>12</td></tr></table>'),
  'club/x&y':page('a club whose id holds an ampersand'),
  'player/b':page('<td>undefined</td> on a page another walk draws by id: this one must leave it alone'),
  'player/c':page('<td>undefined</td>'),
  'player/d':page('<svg><path d="M0,NaN L4,2"/></svg> and [object Object]'),
  'player/e':page('two headings','<h1>One</h1><h1>Two</h1>'),
  'player/f':page('no heading',''),
  'player/h':'<header></header><main class="container main"><div class="white-panel" role="status"><p>Loading results…</p></div></main>',
  'player/i':'<header></header><main class="container main"><div class="white-panel" role="alert"><p>Results could not be loaded.</p><button class="ghost-btn" id="archive-reload">Reload page</button></div></main>',
  'player/k':page('<td>null</td> is the name of a club here, and annulled or NaNa are ordinary words'),
  'player/l':'<p>a page without its main part</p>',
  'player/m':page('a sound page, drawn while a file was missing'),
  'player/n':page('a sound page, drawn while something outside the build was asked for'),
 };
 let asked=null;
 const tab={form:'self-check',lang:'el',notFound:strip(mainOf(gone)),inSource:word=>word==='null',athletes:new Set(['a','b','old']),
  missing:()=>asked==='player/m'?['records/lost.json']:[],outside:()=>asked==='player/n'?['https://example.org/x']:[],
  async go(route){asked=route;if(route==='player/j')throw new Error('boom');return Object.prototype.hasOwnProperty.call(pages,route)?pages[route]:gone;}};
 const report={pages:0,links:0,counts:{},faults:[],excused:{}};
 const seeds=['home',...'acdefghijklmn'.split('').map(letter=>'player/'+letter)];
 await walk(tab,seeds,new Set(['player/b']),report,1);
 const got=report.faults.map(f=>`${f.kind} ${f.route}`).sort();
 const want=['error player/j','error player/l','file player/m','heading player/e','heading player/f','link player/a','link home','link h2h/a','link h2h/a/b','missing player/g','outside player/n','stuck player/h','stuck player/i','value player/c','value player/d','value player/d'].sort();
 assert.deepStrictEqual(got,want,'The check finds each kind of fault once, on the page that has it, and none on a sound page');
 const dead=route=>report.faults.find(f=>f.kind==='link'&&f.route===route).detail;
 assert.strictEqual(dead('player/a'),'to #player/ghost','A dead link is reported on the page that holds it');
 assert.strictEqual(dead('home'),'to #h2h/a/zz (the archive holds no athlete zz)','A comparison with an athlete the archive does not hold is a dead link');
 assert.strictEqual(dead('h2h/a/b'),'to #h2h/b/zz (the archive holds no athlete zz)','The links of a comparison two links from a seed are still checked by address');
 assert(report.faults.filter(f=>f.kind==='value').every(f=>/^(undefined|NaN|\[object Object\]) in: /.test(f.detail)),'An unfilled value is quoted with the markup around it');
 // 14 seeds, less the one that threw, and seven pages reached only by a link: the season (once,
 // though two links spell it differently), the club, the ghost, three comparisons linked from
 // the home page and one linked from the first of them. "player/b" and "h2h/b/a" are not drawn.
 assert.strictEqual(report.pages,20,'Each page is drawn once, including the pages reached only by a link');
 assert.strictEqual(report.counts.value,3);
 assert.deepStrictEqual(report.excused,{null:1},'A word that is part of the archive\'s own text is not a fault, and is noted');
 // A fault on many pages is counted in full and listed in part.
 const many={pages:0,links:0,counts:{},faults:[],excused:{}};
 await walk({...tab,go:async()=>'<main><h1>Title</h1><td>undefined</td></main>'},Array.from({length:40},(_,n)=>'event/'+n),new Set(),many);
 assert(many.counts.value===40&&many.faults.length===LISTED,'A fault on many pages is counted on each and listed for the first few');
 // Of many comparisons one in COMPARED is drawn; the first always is.
 const sampled={pages:0,links:0,counts:{},faults:[],excused:{}};
 const pairs=Array.from({length:25},(_,n)=>`<a href="#h2h/a/p${n}">${n}</a>`).join('');
 await walk({...tab,athletes:new Set(['a',...Array.from({length:25},(_,n)=>'p'+n)]),go:async route=>route==='home'?page(pairs):'<main><h1>Title</h1>a comparison</main>'},['home'],new Set(),sampled);
 assert(sampled.pages===1+Math.ceil(25/COMPARED)&&!sampled.faults.length,'Of many comparisons a sample is drawn');
 // Links that lead on without end stop the walk with a message, not with the time limit.
 const endless={pages:0,links:0,counts:{},faults:[],excused:{}};
 let made=0;
 await walk({...tab,go:async()=>page(`<a href="#maze/${made++}">on</a><a href="#maze/${made++}">and on</a>`)},['home'],new Set(),endless);
 assert(endless.counts.run===1&&endless.pages<1100&&/leads on without end/.test(endless.faults[0].detail),'A kind of link that never ends stops the walk');
}

// ---------------------------------------------------------------------------------------------
// One form of the build, walked in this process.
function inlineData(html){
 const open='id="site-data">',at=html.indexOf(open);
 if(at<0)return null;
 return html.slice(at+open.length,html.indexOf('</script>',at));
}
const pinned=day=>{const at=day+'T09:00:00Z';return class extends Date{constructor(...args){if(args.length)super(...args);else super(at);}static now(){return new Date(at).getTime();}};};

function openTab(form,lang,raw,script,inline,athletes){
 const container={innerHTML:''},handlers={};
 const today=process.env.GREEK_TT_TEST_TODAY||null;
 let asked=0,read=[],missing=[],outside=[];
 const files=new Set();
 // The page's own requests, answered from the build: a relative path is a file under dist/.
 const fetcher=url=>{
  asked++;
  const refused={ok:false,json:async()=>{throw new Error('not in the build');}};
  if(typeof url!=='string'||/^[a-z][a-z0-9+.-]*:|^\/\//i.test(url)||url.split(/[?#]/)[0].split('/').includes('..')){outside.push(String(url));return Promise.resolve(refused);}
  const file=url.split(/[?#]/)[0];
  let body;
  try{body=fs.readFileSync(path.join(root,'dist',file),'utf8');}catch{missing.push(file);return Promise.resolve(refused);}
  files.add(file);read.push(body);
  return Promise.resolve({ok:true,json:async()=>JSON.parse(body)});
 };
 const context={
  document:{referrer:'',title:'',documentElement:{lang:'el'},getElementById(id){return id==='site-data'?{textContent:raw}:id==='app'?container:null;},addEventListener(name,fn){handlers[name]=fn;}},
  window:{addEventListener(name,fn){handlers['window:'+name]=fn;},scrollTo(){}},
  localStorage:{getItem(key){return key==='tt_lang'?lang:null;},setItem(){},removeItem(){}},
  location:{hash:'#home'},Intl,URL,encodeURIComponent,decodeURIComponent,console:{log(){},warn(){},error(){}},fetch:fetcher,...(today?{Date:pinned(today)}:{}),
 };
 vm.runInNewContext(script,context,{timeout:120000});
 assert.strictEqual(context.document.documentElement.lang,lang,`The ${form} page opens in the language asked for (${lang})`);
 const flush=()=>new Promise(resolve=>setImmediate(resolve));
 const excused=new Map();
 let at=null;
 const tab={form,lang,files,notFound:null,athletes,at:()=>at,
  missing:()=>missing,outside:()=>outside,
  async go(route){
   at=route;read=[];missing=[];outside=[];
   context.location.hash='#'+route;
   handlers['window:hashchange']();
   // A page that reads a file draws itself again when the file arrives, and may then ask for
   // another: wait until a whole turn passes without a new request.
   for(let turn=0;turn<100;turn++){const before=asked;await flush();if(asked===before)break;}
   return container.innerHTML;
  },
  // Is this word part of the archive's own text on this page: in the data the page carries, or in
  // a file it read to draw this page? Looked up only when a page shows the word.
  inSource(word){
   if(!excused.has(word))excused.set(word,hasWord(inline(),word));
   return excused.get(word)||read.some(body=>hasWord(JSON.parse(body),word));
  },
 };
 return tab;
}

async function walkForm(form){
 const started=Date.now();
 const report={form,pages:0,links:0,files:0,counts:{},faults:[],excused:{},drawn:{}};
 const script=fs.readFileSync(path.join(root,'src','app.js'),'utf8');
 const raw=inlineData(fs.readFileSync(path.join(root,FORMS[form]),'utf8'));
 assert(raw,`${FORMS[form]} carries the site's data`);
 // The hosted page lists every competition, club and athlete, as the portable one does, and is
 // small: the list of pages to draw is read from it for both forms.
 const listed=JSON.parse(inlineData(fs.readFileSync(path.join(root,FORMS.hosted),'utf8')));
 let parsed=form==='hosted'?listed:null;
 const inline=()=>parsed||(parsed=JSON.parse(raw));
 const byId=[['event',listed.events],['club',listed.clubs],['player',listed.players]].flatMap(([view,rows])=>rows.map(row=>`${view}/${encodeURIComponent(row.id)}`));
 assert(listed.events.length&&listed.clubs.length&&listed.players.length,'The build lists competitions, clubs and athletes');
 const known=new Set([...FIXED,...byId].map(plain));
 // An athlete merged into another keeps working in an address: the page opens the kept one.
 const merged=listed.meta&&listed.meta.identity_corrections&&listed.meta.identity_corrections.players||{};
 const athletes=new Set([...listed.players.map(row=>row.id),...Object.keys(merged)]);
 if(form==='hosted'){
  // Every result file the page can ask for is in the build, also those no drawn page reads (past ranking lists).
  const parts=listed.meta&&listed.meta.partitions;
  assert(parts&&Object.keys(parts).length,'The hosted page names its result files');
  for(const kind of Object.keys(parts))for(const file of new Set(Object.values(parts[kind]))){
   report.files++;
   if(!fs.existsSync(path.join(root,'dist',file))){report.counts.file=(report.counts.file||0)+1;if(report.faults.length<LISTED)report.faults.push({kind:'file',form,lang:'el',route:`the page's list of ${kind} files`,detail:file});}
  }
 }
 let current=null;
 process.on('unhandledRejection',error=>{report.counts.error=(report.counts.error||0)+1;report.faults.push({kind:'error',form,lang:current&&current.lang,route:current&&current.at()||'(before the first page)',detail:String(error&&error.stack||error).split('\n').slice(0,3).join(' | ')});});
 for(const lang of ['el','en']){
  const tab=current=openTab(form,lang,raw,script,inline,athletes);
  tab.notFound=strip(mainOf(await tab.go('player/no-such-athlete-'+'x'.repeat(12)))||'');
  assert(tab.notFound.length>10,'An address with no page behind it draws the "not found" page');
  const seeds=lang==='el'?[...FIXED,...byId]:[...FIXED,...byId.filter((_,n)=>n%SAMPLE===0)];
  const before=report.pages;
  await walk(tab,seeds,known,report);
  report.drawn[lang]=report.pages-before;
  if(form==='hosted')assert(tab.files.size>seeds.length/2,'The hosted page read its results from the build');
 }
 report.seconds=Math.round((Date.now()-started)/1000);
 report.memory=Math.round(process.resourceUsage().maxRSS/1024);
 return report;
}

// ---------------------------------------------------------------------------------------------
function inChild(form){
 return new Promise(resolve=>{
  const env={...process.env};
  delete env.NODE_V8_COVERAGE;  // the walk asserts nothing about lines; recording it would only slow it
  const child=spawn(process.execPath,['--expose-gc',`--max-old-space-size=${HEAP_MB}`,__filename,'--form',form],{env,stdio:['ignore','pipe','inherit']});
  let out='',late=false;
  const timer=setTimeout(()=>{late=true;child.kill('SIGKILL');},MINUTES*60*1000);
  child.stdout.on('data',chunk=>{out+=chunk;});
  child.on('error',error=>{clearTimeout(timer);resolve({form,stopped:`it could not be started: ${error.message}`});});
  child.on('close',(code,signal)=>{
   clearTimeout(timer);
   if(late)return resolve({form,stopped:`it had not finished after ${MINUTES} minutes and was ended; a page may hang while it is drawn`});
   if(code!==0||signal)return resolve({form,stopped:`it ended early (${signal||'exit status '+code}); the lines above say why. Out of memory means the build has outgrown the ${HEAP_MB} MB this check allows (HEAP_MB in tests/every_page.js)`});
   try{resolve(JSON.parse(out));}catch{resolve({form,stopped:'its report could not be read'});}
  });
 });
}

async function main(){
 await selfCheck();
 const absent=[...Object.values(FORMS),'dist/records'].filter(file=>!fs.existsSync(path.join(root,file)));
 if(absent.length){
  console.error(`FAIL: tests/every_page.js draws the build, and ${absent.join(', ')} ${absent.length>1?'are':'is'} not there. Run python3 scripts/import_csv.py and python3 scripts/build.py first (scripts/check_all.sh does).`);
  process.exitCode=1;return;
 }
 const reports=await Promise.all(Object.keys(FORMS).map(inChild));
 const number=n=>n.toLocaleString('en-US');
 const faults=[],counts={};
 for(const report of reports){
  if(report.stopped){faults.push({kind:'run',form:report.form,lang:'',route:`the ${report.form} form`,detail:report.stopped});counts.run=(counts.run||0)+1;continue;}
  faults.push(...report.faults);
  for(const kind of Object.keys(report.counts))counts[kind]=(counts[kind]||0)+report.counts[kind];
  console.log(`  ${report.form}: ${number(report.pages)} pages drawn (${number(report.drawn.el)} in Greek, ${number(report.drawn.en)} in English), ${number(report.links)} links${report.files?`, ${number(report.files)} result files present`:''}; ${report.seconds} s, at most ${number(report.memory)} MB in memory`);
  // Said every time, because from then on a real fault that prints the same word would pass too.
  for(const word of Object.keys(report.excused))console.log(`    note: "${word}" is part of the archive's own text (a name, say), so it was not counted as an unfilled value on the ${number(report.excused[word])} page${report.excused[word]>1?'s':''} that show it`);
 }
 const total=Object.values(counts).reduce((sum,n)=>sum+n,0);
 if(!total){
  console.log(`PASS: every page of the build draws without a fault (${number(reports.reduce((sum,r)=>sum+r.pages,0))} page draws in two forms)`);
  return;
 }
 for(const kind of Object.keys(KINDS)){
  if(!counts[kind])continue;
  const listed=faults.filter(f=>f.kind===kind);
  console.error(`\n${KINDS[kind]}: ${number(counts[kind])} time${counts[kind]>1?'s':''}${counts[kind]>listed.length?`, the first ${listed.length} of them`:''}`);
  for(const f of listed)console.error(`  ${[f.form,f.lang].filter(Boolean).join(', ')}: ${f.route.includes(' ')?'':'#'}${f.route}${f.detail?' — '+f.detail:''}`);
 }
 console.error(`\nFAIL: ${number(total)} fault${total>1?'s':''} in the pages of the build. To see a page, open index.html#<the address after the # above>.`);
 process.exitCode=1;
}

if(process.argv[2]==='--form'){
 walkForm(process.argv[3]).then(report=>process.stdout.write(JSON.stringify(report)),error=>{console.error(error);process.exitCode=1;});
}else{
 main().catch(error=>{console.error(error);process.exitCode=1;});
}
