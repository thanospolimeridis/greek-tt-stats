'use strict';
const fs=require('fs');
const path=require('path');
const vm=require('vm');
const assert=require('assert');
const root=path.join(__dirname,'..');
const script=fs.readFileSync(path.join(root,'src','app.js'),'utf8');
// The file's own text runs under its name, so a stack trace and the test coverage recording
// (scripts/code_coverage.py) can place its lines. An edited copy is other text and stays unnamed.
const scriptUrl=require('url').pathToFileURL(path.join(root,'src','app.js')).href;
const published=JSON.parse(fs.readFileSync(path.join(root,'data','catalog.json'),'utf8'));
const db={events:JSON.parse(fs.readFileSync(path.join(root,'data','verified_events.json'),'utf8')),players:[],clubs:[],matches:[],fixtures:[],rankings:[],meta:{data_coverage:'event_catalog_only'}};
let checks=0;
function check(value,message){assert(value,message);checks++}
// The footer's visit-count element, the last thing in its line: writing to it changes only what it holds.
function visitSlot(container){
  const open='<span id="visit-total">',html=container.innerHTML,at=html.indexOf(open),end=html.indexOf('</span></div>',at);
  return at<0||end<0?null:{set innerHTML(value){container.innerHTML=html.slice(0,at+open.length)+value+html.slice(end)}};
}
// Where a check depends on today's date, `clock` gives the code under test a fixed one: a day
// (taken at 09:00 UTC) or a full timestamp. Every other check must pass on any day, because this
// file runs before each unattended weekly publish: GREEK_TT_TEST_TODAY=1999-01-01 (or 2099-01-01)
// runs the whole file as if on that day, to find a check that would start failing with time.
const everyday=process.env.GREEK_TT_TEST_TODAY||null;
let clock=everyday;
const pinned=stamp=>{const at=stamp.includes('T')?stamp:stamp+'T09:00:00Z';return class extends Date{constructor(...args){if(args.length)super(...args);else super(at)}static now(){return new Date(at).getTime()}}};
function render(route,data=db,lang='el',fetcher,{source=script,referrer='',...extras}={}){
  const container={innerHTML:''};
  const handlers={};
  const context={
    document:{referrer,documentElement:{lang:'el'},getElementById(id){return id==='site-data'?{textContent:JSON.stringify(data)}:id==='app'?container:id==='visit-total'?visitSlot(container):null},addEventListener(name,fn){handlers[name]=fn}},
    window:{addEventListener(name,fn){handlers[name]=fn},scrollTo(){}},
    localStorage:{getItem(){return lang},setItem(){}},
    location:{hash:'#'+route},Intl,URL,encodeURIComponent,decodeURIComponent,console,fetch:fetcher,...(clock?{Date:pinned(clock)}:{}),...extras
  };
  vm.runInNewContext(source,context,source===script?{timeout:5000,filename:scriptUrl}:{timeout:5000});
  return {get html(){return container.innerHTML},set html(value){container.innerHTML=value},handlers,context,
    change(id,value){handlers.change({target:{id,value}})},
    click(id){handlers.click({target:{closest(sel){return sel==='#'+id?{}:null}}})},
    search(value){handlers.input({target:{id:'search-roster',value,matches(){return true}}})}};
}
for(const route of ['home','events','players','clubs','rankings','h2h','about','event/ttscore-777']){
  check(render(route,published).html.includes('</main>'),'Published data route '+route);
}
check(render('players').html.includes('Δεν έχουν εισαχθεί'),'Honest empty player state');
check(render('%broken').html.includes('404'),'Malformed hash does not crash');
check(render('player/missing').html.includes('404'),'Unknown player');
const versioned=structuredClone(db);versioned.meta.version='1.4.2';
check(render('home',versioned).html.includes('CHANGELOG.md" rel="noopener noreferrer" target="_blank">v1.4.2 ↗</a>')&&!render('home').html.includes('CHANGELOG.md'),'The footer names the release and links to its notes; an unversioned copy shows none');
const sample=structuredClone(db);
sample.clubs=[{id:'c1',name:'Test Club'},{id:'c2',name:'Other Club'}];
sample.players=[{id:'p1',name:'Γιώργος Παίκτης',club_id:'c1',aliases:'George Player'},{id:'p2',name:'Player Two',club_id:'c2'}];
sample.matches=[
 {id:'m1',event_id:'ttscore-777',date:'2026-02-03',player1_id:'p1',player2_id:'p2',winner_id:'p1',score1:3,score2:1,games:[[11,5],[5,11],[11,8],[11,7]],status:'completed',source_url:'https://app.ttscore.io/test'},
 {id:'m2',event_id:'ttscore-777',date:'2026-02-04',player1_id:'p1',player2_id:'p2',winner_id:'p2',score1:0,score2:3,status:'walkover',source_url:'https://app.ttscore.io/test'}];
sample.rankings=[
 {id:'r1',player_id:'p1',category:'Men',date:'2026-02-03',rank:15,points:99,source_url:'https://app.ttscore.io/test'},
 {id:'r2',player_id:'p1',category:'Men',date:'2026-01-03',rank:20,points:88,source_url:'https://app.ttscore.io/test'}];
sample.fixtures=[{id:'f1',event_id:'ttscore-777',home_club_id:'c1',away_club_id:'c2',status:'completed',date:'2026-02-03',home_score:4,away_score:1,source_url:'https://app.ttscore.io/test'}];
check(render('player/p1',sample).html.includes('100%'),'Walkover excluded from win rate');
const rankingsOnly=structuredClone(sample);rankingsOnly.matches=[];
const missingHistory=render('player/p1',rankingsOnly,'en').html;
check(missingHistory.includes('No completed singles results have been imported for this player yet.')&&missingHistory.includes('#15'),'Ranking-only profile explicitly distinguishes missing match history');
check(!missingHistory.includes('<strong>0</strong>')&&(missingHistory.match(/<strong>—<\/strong>/g)||[]).length===3,'Missing history does not imply zero career wins or losses');
check(render('player/p1',rankingsOnly,'el').html.includes('Αυτό δεν σημαίνει ότι δεν έχει αγωνιστεί'),'Greek profile explains missing results');
const second=render('player/p2',sample,'en');
check(second.html.includes('✕ 1–3'),'Score oriented to profile player');
check(second.html.includes('5–11, 11–5, 8–11, 7–11'),'Game scores oriented to player');
check(second.html.includes('Walkover'),'Non-completed result visible in history');
const h2h=render('h2h/p2/p1',sample,'en');
check(h2h.html.includes('Player Two · 0'),'H2H excludes walkover');
check(h2h.html.includes('✕ 1–3'),'H2H score orientation');
check(h2h.html.includes('</table></div></div></main>')&&!/>\}</.test(h2h.html),'H2H results are not followed by a stray template brace');
check(render('h2h/p2/p2',sample,'en').html.includes('two distinct'),'Self-comparison prevented');
check(h2h.context.document.title==='Player Two – Γιώργος Παίκτης · Head to head · Greek TT Archive','A comparison names both athletes in the page title');
check(!h2h.html.includes('<select')&&h2h.html.includes('href="#h2h/-/p1"')&&h2h.html.includes('href="#h2h/p2"'),'Each chosen athlete can be changed without losing the other');
// Head to head is a search whose results are links, so every comparison has an address.
const picker=render('h2h',sample,'en');
const typeInto=(view,id,value)=>view.handlers.input({target:{id,value,matches:sel=>sel.split(',').includes('#'+id)}});
check(picker.html.includes('id="h2h-search1"')&&picker.html.includes('id="h2h-search2"')&&!picker.html.includes('<option'),'H2H starts with two searches, not two lists of every athlete');
typeInto(picker,'h2h-search1','giorgos');
check(picker.html.includes('href="#h2h/p1"')&&!picker.html.includes('href="#h2h/p2"'),'H2H search finds an athlete by transliterated name and links to the choice');
typeInto(picker,'h2h-search2','player');
check(picker.html.includes('href="#h2h/-/p2"')&&picker.html.includes('value="giorgos"'),'The second search keeps the first one as typed');
picker.context.location.hash='#h2h/p1';picker.handlers.hashchange();
check(picker.html.includes('class="h2h-picked"')&&picker.html.includes('href="#h2h/p1/p2"')&&picker.html.includes('Player Two · 1'),'With one athlete chosen, the most-played opponents are offered as links');
typeInto(picker,'h2h-search2','γιωργος');
check(picker.html.includes('There are no records matching'),'The athlete already chosen is not offered again');
check(render('h2h/missing/p1',sample,'en').html.includes('id="h2h-search1"'),'An unknown athlete in a comparison link leaves that side to be chosen');
const enter=render('h2h',sample,'en');let prevented=false;
enter.handlers.keydown({key:'Enter',preventDefault(){prevented=true},target:{id:'h2h-search1',matches:sel=>sel.split(',').includes('#h2h-search1'),parentElement:{querySelector:sel=>sel==='.h2h-results a'?{getAttribute:()=>'#h2h/p1'}:null}}});
check(prevented&&enter.context.location.hash==='#h2h/p1','Enter in a comparison search picks the first athlete listed');
enter.handlers.keydown({key:'Enter',preventDefault(){throw new Error('no result to pick')},target:{id:'h2h-search2',matches:()=>true,parentElement:{querySelector:()=>null}}});
check(enter.context.location.hash==='#h2h/p1','Enter without results changes nothing');
check(render('player/p1',sample,'en').html.includes('href="#h2h/p1"'),'The profile opens the comparison with its athlete chosen');
// Freshness: the dates come from the build; nothing is shown when the build gave none.
const dated=structuredClone(sample);dated.meta={...dated.meta,data_through:{results:'2026-11-15',checked:'2026-11-20',rankings:'2026-10-01'}};
check(render('home',dated,'en').html.includes('<p class="fresh-note">Results through 15 Nov 2026 · source checked 20 Nov 2026 · ranking of 1 Oct 2026</p>'),'Home says how fresh the results, the source check and the ranking are');
check(render('home',dated).html.includes('Αποτελέσματα έως 15 Νοε 2026 · έλεγχος πηγής 20 Νοε 2026 · κατάταξη 1 Οκτ 2026')&&render('about',dated,'en').html.includes('Results through 15 Nov 2026'),'Freshness is shown in Greek and on About');
dated.meta.data_through={results:'2026-11-15'};
check(render('home',dated,'en').html.includes('<p class="fresh-note">Results through 15 Nov 2026</p>')&&!render('home',sample,'en').html.includes('fresh-note'),'Only the dates the build knows are shown');
// The week's digest: the build chooses the week and the rows (weekly_digest in build.py); the page lays them out.
const weekly=structuredClone(sample);
weekly.meta={...weekly.meta,digest:{from:'2026-11-23',to:'2026-11-29',matches:1204,events:1,players:159,
 best_wins:[{player:'p1',position:104,beaten:55,category:'Men',event:'ttscore-777',score:[3,1]}],
 closest:[{winner:'p2',loser:'p1',event:'ttscore-777',score:[3,2],games:[[11,9],[7,11],[11,8],[2,11],[22,20]]}],
 most_wins:[{player:'p1',won:7,lost:0,games:[21,0]}]}};
const weekEn=render('home',weekly,'en').html,weekEl=render('home',weekly).html;
const digestPart=(html,from,to)=>html.slice(html.indexOf(from),html.indexOf(to,html.indexOf(from)));
check(weekEn.includes('<h3 id="digest-title">Latest week of play</h3><span class="smalltext">23 Nov 2026 – 29 Nov 2026</span>')&&weekEn.includes('<p class="digest-counts"><b>1,204</b> singles matches · <b>1</b> competition · <b>159</b> athletes</p>'),'Home heads the digest with its week and what was played in it');
check(weekEn.indexOf('id="digest-title"')>0&&weekEn.indexOf('id="digest-title"')<weekEn.indexOf('Latest competitions'),'The digest comes before the list of competitions');
const bestPart=digestPart(weekEn,'Wins over a higher-ranked opponent','Closest matches');
check(bestPart.includes('<a class="listname" href="#player/p1">Γιώργος Παίκτης</a>')&&bestPart.includes('<div class="rank-group-head"><strong>Men</strong></div>')&&bestPart.includes('<b>#104</b> beat <b>#55</b> · <a class="digest-event" href="#event/ttscore-777">')&&bestPart.includes('<div class="digest-value"><b>3–1</b></div>'),'A win over a higher-ranked opponent names its ranking list, the winner, both positions, the competition and the score');
check(!bestPart.includes('#player/p2')&&!bestPart.includes('Player Two'),'The beaten opponent is shown as a position, never by name');
const closePart=digestPart(weekEn,'Closest matches','Most wins');
check(closePart.includes('<a class="listname" href="#player/p2">Player Two</a> <span class="smallmuted">–</span> <a class="listname" href="#player/p1">Γιώργος Παίκτης</a>')&&closePart.includes('11–9, 7–11, 11–8, 2–11, 22–20 · <a class="digest-event" href="#event/ttscore-777">')&&closePart.includes('<b>22–20</b>'),'A close match names the winner first, every game and the final game it was decided in');
check(digestPart(weekEn,'Most wins','The seven days').includes('<div class="listmeta">games 21–0</div></div><div class="digest-value"><b>7–0</b></div>'),'Most wins shows matches won and lost and the games behind them');
check(weekEl.includes('Η τελευταία αγωνιστική εβδομάδα')&&weekEl.includes('<b>1.204</b> αγώνες απλού · <b>1</b> διοργάνωση · <b>159</b> αθλητές')&&weekEl.includes('<b>#104</b> νίκησε το <b>#55</b>')&&weekEl.includes('σετ 21–0')&&weekEl.includes('Οι πιο αμφίρροπες αναμετρήσεις')&&weekEl.includes('23 Νοε 2026 – 29 Νοε 2026'),'The digest is shown in Greek');
for(const [name,value] of [['class="digest-counts"',1],['class="digest-row"',3],['<section class="white-panel"><h3>',3]])check(digestPart(weekEn,'<section class="digest"','Latest competitions').split(name).length-1===value,'The digest holds one line of counts and one row in each of three panels: '+name);
const thin=structuredClone(weekly);thin.meta.digest={from:'2026-11-29',to:'2026-11-29',matches:1,events:2,players:2,best_wins:[{player:'p1',position:9,beaten:2,category:'Men'}],closest:[],most_wins:[]};
const thinHome=render('home',thin,'en').html,thinPart=digestPart(thinHome,'<section class="digest"','Latest competitions');
check(thinPart.includes('<b>1</b> singles match · <b>2</b> competitions · <b>2</b> athletes')&&thinPart.includes('<b>#9</b> beat <b>#2</b></div></div><div class="digest-value"><b></b></div>'),'One match is counted in the singular, and a row without a score or a competition leaves them out');
const twoLists=structuredClone(weekly);twoLists.meta.digest.best_wins=[{player:'p2',position:30,beaten:12,category:'Γυναίκες'},{player:'p1',position:60,beaten:5,category:'Άνδρες'},{player:'p2',position:90,beaten:10,category:'Άνδρες'},{player:'p1',position:8,beaten:3}];
const listsPart=digestPart(render('home',twoLists,'en').html,'Wins over a higher-ranked opponent','Closest matches');
check([...listsPart.matchAll(/<strong>([^<]*)<\/strong><\/div>|<b>#(\d+)<\/b> beat/g)].map(m=>m[1]===undefined?m[2]:m[1]).join()==='Άνδρες,60,90,Γυναίκες,30,,8','Best wins are grouped by ranking list, the men\'s list first, in the order the build gave within each');
check(!thinPart.includes('Closest matches')&&!thinPart.includes('Most wins')&&!thinPart.includes('undefined'),'A list with no rows gets no panel');
thin.meta.digest={from:'2026-11-29',to:'2026-11-29',matches:3,players:6};
check(render('home',thin,'en').html.includes('<p class="digest-counts"><b>3</b> singles matches · <b>6</b> athletes</p><div class="digest-grid"></div>'),'A week without list rows still says what was played; a count the build left out is not shown');
thin.meta.digest.matches=0;
check(!render('home',thin,'en').html.includes('digest')&&!render('home',sample,'en').html.includes('digest'),'Without a week of results there is no digest');
// The build and the page must agree on the digest's shape, so the hosted page as built is rendered here.
const builtPath=path.join(root,'dist','index.html');
assert(fs.existsSync(builtPath),'dist/index.html is missing: run scripts/build.py before the frontend checks');
const built=JSON.parse(fs.readFileSync(builtPath,'utf8').match(/id="site-data">([\s\S]*?)<\/script>/)[1]),builtDigest=built.meta.digest;
check(built.matches.length===0&&builtDigest&&builtDigest.matches>0,'The hosted page as built holds no matches and carries the digest');
const builtHome=render('home',built,'en').html,builtPart=digestPart(builtHome,'<section class="digest"','Latest competitions');
const builtName=id=>'>'+built.players.find(p=>p.id===id).name.replace(/&/g,'&amp;')+'</a>';
check(builtPart.includes(`<b>${builtDigest.matches.toLocaleString('en-US')}</b> singles match`)&&!/undefined|NaN|>—</.test(builtPart),'The built digest renders with every field filled');
for(const r of builtDigest.best_wins)check(builtPart.includes(builtName(r.player))&&builtPart.includes(`<strong>${r.category}</strong>`)&&builtPart.includes(`<b>#${r.position}</b> beat <b>#${r.beaten}</b>`)&&builtPart.includes(`<b>${r.score.join('–')}</b>`),'Built best win of '+r.player);
for(const r of builtDigest.closest)check(builtPart.includes(builtName(r.winner)+' <span class="smallmuted">–</span> <a class="listname" href="#player/'+r.loser+'"')&&builtPart.includes(r.games.map(g=>g.join('–')).join(', '))&&r.games.length===r.score[0]+r.score[1],'Built close match won by '+r.winner);
for(const r of builtDigest.most_wins)check(builtPart.includes(builtName(r.player))&&builtPart.includes(`games ${r.games.join('–')}`)&&builtPart.includes(`<b>${r.won}–${r.lost}</b>`),'Built most wins of '+r.player);
check(builtDigest.best_wins.length+builtDigest.closest.length+builtDigest.most_wins.length===builtPart.split('class="digest-row"').length-1,'Every row the build chose is on the page');
// The ranking panel names each senior list's climbers: the top 100's largest gains since the previous list.
const climbing=structuredClone(sample);
climbing.players.push({id:'p3',name:'Third Player'},{id:'p4',name:'Fourth Player'},{id:'p5',name:'Fifth Player'},{id:'p6',name:'Sixth Player'},{id:'p7',name:'Seventh Player'});
climbing.rankings=[['p1',15,20],['p2',3,2],['p3',40,52],['p4',101,300],['p5',9,0],['p6',60,65],['p7',70,80]].map(([player_id,rank,previous_rank])=>({id:'c-'+player_id,player_id,category:'Men',date:'2026-02-03',rank,points:50,previous_rank,source_url:'https://app.ttscore.io/test'}));
const climbHome=render('home',climbing,'en').html,climbPart=digestPart(climbHome,'<div class="rank-climb">','</section>');
check(climbPart.includes('Biggest climbers in the top 100')&&[...climbPart.matchAll(/class="rank-climb-row" href="#player\/(p\d)"/g)].map(m=>m[1]).join()==='p3,p7,p1','The ranking panel lists the three largest gains inside the top 100, the largest first');
check(climbPart.includes('<span class="listname ellipsis">Third Player</span><span class="move up" title="Up 12 places since the previous list (#52)">')&&climbPart.includes('<span class="rank-num">#40</span>'),'A climber is shown with the places gained and the position reached');
check(render('home',climbing).html.includes('Μεγαλύτερη άνοδος στις 100 πρώτες θέσεις')&&!render('home',sample,'en').html.includes('rank-climb'),'The climbers are labelled in Greek, and left out when no list has a previous one');
const refreshed=structuredClone(sample);refreshed.meta={...refreshed.meta,provenance:{coverage:{event_catalog:{count:1,seasons:['2025-26']},batch:{attempted:19,eligible:19,pending:0,deferred:[],as_of:'2026-11-27',kind:'refresh'}}}};
check(render('about',refreshed,'en').html.includes('19/19 competitions in progress or new checked in the latest refresh'),'About describes a refresh as a refresh');
delete refreshed.meta.provenance.coverage.batch.kind;
check(render('about',refreshed,'en').html.includes('19/19 additional competitions checked'),'About keeps the archive wording for an archive batch');
// Page titles
for(const [route,lang,title] of [['home','el','Greek TT Archive — Ελληνική Επιτραπέζια Αντισφαίριση'],['home','en','Greek TT Archive — Greek table tennis results'],['player/p1','en','Γιώργος Παίκτης · Greek TT Archive'],['club/c2','en','Other Club · Greek TT Archive'],['rankings','el','Κατατάξεις · Greek TT Archive'],['h2h','en','Head to head · Greek TT Archive'],['player/missing','en','404 · Greek TT Archive'],['nowhere','en','404 · Greek TT Archive']]){
  check(render(route,sample,lang).context.document.title===title,'Page title for '+route+' ('+lang+')');
}
const titled=render('home',sample,'en');titled.context.location.hash='#event/ttscore-777';titled.handlers.hashchange();
check(titled.context.document.title.endsWith(' · Greek TT Archive')&&!titled.context.document.title.startsWith('404'),'The title follows navigation');
// Reviewed identity corrections: old links open the kept identity and the page says what it includes.
const fixed=structuredClone(sample);
fixed.meta={...fixed.meta,identity_corrections:{players:{'httf-12340':'p1','ttscore-local-7-1':'p1'},clubs:{c1x:'c1'}}};
fixed.clubs[0].aliases='T.E.S.T Club';
const oldLink=render('player/httf-12340',fixed,'en');
check(oldLink.html.includes('Γιώργος Παίκτης')&&oldLink.context.document.title==='Γιώργος Παίκτης · Greek TT Archive','A link to a merged registration number opens the kept athlete');
check(oldLink.html.includes('Includes matches the source recorded as Reg. 12340, no registration number'),'A corrected profile names the source identities it includes');
check(!render('player/p2',fixed,'en').html.includes('Includes matches the source recorded'),'Other profiles carry no correction note');
const oldClub=render('club/c1x',fixed,'en');
check(oldClub.html.includes('Test Club</h1>')&&oldClub.html.includes('Also written in the source as: T.E.S.T Club'),'A merged club name opens the kept club, which lists the other spelling');
check(render('h2h/httf-12340/p2',fixed,'en').html.includes('Γιώργος Παίκτης · 1'),'Comparison links accept a merged registration number');
const fixedSearch=render('clubs',fixed,'en');fixedSearch.search('T.E.S.T');
check(fixedSearch.html.includes('Test Club')&&!fixedSearch.html.includes('Other Club'),'A club is found by its other source spelling');
// Corrections and removal requests
const report='href="https://github.com/thanospolimeridis/greek-tt-stats/issues/new"';
check(render('home',sample,'en').html.includes(report)&&render('player/p1',sample).html.includes('Διόρθωση ή αφαίρεση στοιχείων'),'Every page links to the corrections and removal route');
const aboutFixed=render('about',fixed,'en').html;
check(aboutFixed.includes('Corrections and removal')&&aboutFixed.includes('3 reviewed identity corrections')&&aboutFixed.includes('Reports are public on GitHub'),'About explains corrections and counts the reviewed identity corrections');
check(!aboutFixed.includes('identity-corrections.json')&&!render('about',sample,'en').html.includes('reviewed identity corrections'),'The corrections download is offered only where the file is published, and no count is shown without corrections');
const rankTable=html=>html.split('<table>')[1]?.split('</table>')[0]||'';
const rankings=render('rankings',sample,'en');
check(rankings.html.includes('#15')&&!rankings.html.includes('#20'),'Latest snapshot default');
check(!rankTable(rankings.html).includes('<th scope="col">Category</th>')&&!rankTable(rankings.html).includes('<td>Men</td>')&&rankings.html.includes('<select id="ranking-category" class="control"><option value="Men" selected>Men</option></select>')&&!rankings.html.includes('All categories'),'The Rankings page shows one category at a time, named only by its picker');
check(rankTable(rankings.html).includes('Γιώργος Παίκτης</a><div class="listmeta">Test Club</div>')&&rankTable(rankings.html).includes('<th scope="col">Won–lost</th>')&&/<b class="won">1<\/b><i>–<\/i><b class="lost">0<\/b>/.test(rankTable(rankings.html)),'A ranking row shows the club under the name and the archive wins and losses');
rankings.change('ranking-date','2026-01-03');check(rankings.html.includes('#20')&&!rankings.html.includes('#15'),'Historical snapshot selection');
// The Rankings page names the date of its lists once, in the date picker, and its rows carry neither a date nor a source link.
const rankNewest=render('rankings',sample,'en');
check(rankNewest.html.includes('<label for="ranking-date">Ranking date</label>')&&rankNewest.html.includes('<option value="latest">3 Feb 2026</option>')&&!rankNewest.html.includes('Latest per category'),'The ranking date picker names the date of the newest lists');
check(!rankNewest.html.includes('value="2026-02-03"')&&rankNewest.html.includes('<option value="2026-01-03" >3 Jan 2026</option>'),'The newest ranking date is offered once, and every earlier date after it');
check(rankTable(rankNewest.html).includes('#15')&&!rankTable(rankNewest.html).includes('<th scope="col">Date</th>')&&!rankTable(rankNewest.html).includes('3 Feb 2026'),'Ranking rows do not repeat the date of their list');
check(!rankTable(rankNewest.html).includes('<th scope="col">Source</th>')&&!rankTable(rankNewest.html).includes('app.ttscore.io'),'Ranking rows carry no source link');
rankNewest.change('ranking-date','2026-01-03');
check(rankNewest.html.includes('<option value="latest">3 Feb 2026</option>')&&rankNewest.html.includes('<option value="2026-01-03" selected>3 Jan 2026</option>')&&rankTable(rankNewest.html).includes('#20')&&!rankTable(rankNewest.html).includes('3 Jan 2026')&&!rankTable(rankNewest.html).includes('app.ttscore.io'),'A past ranking list is named by the picker alone as well');
check(render('rankings',sample).html.includes('<label for="ranking-date">Ημερομηνία κατάταξης</label>')&&render('rankings',sample).html.includes('<option value="latest">3 Φεβ 2026</option>')&&!render('rankings',sample).html.includes('Τελευταίο ανά κατηγορία'),'The Greek ranking date picker names the date as well');
{
 // Each category's list is shown alone, so its picker names the date of that category's newest list.
 const uneven=structuredClone(sample);uneven.players=[...uneven.players,{id:'w1',name:'Woman One',aliases:[]}];
 uneven.rankings=[...uneven.rankings,{id:'rw',player_id:'w1',category:'Women',date:'2026-01-03',rank:7,points:60,source_url:'https://app.ttscore.io/test'}];
 const twoCats=render('rankings',uneven,'en');
 check(twoCats.html.includes('<option value="Men" selected>Men</option><option value="Women" >Women</option></select>')&&twoCats.html.includes('<option value="latest">3 Feb 2026</option>')&&rankTable(twoCats.html).includes('#15')&&!rankTable(twoCats.html).includes('#7')&&!rankTable(twoCats.html).includes('<th scope="col">Date</th>'),'The Rankings page opens on the first category, with its own newest date');
 twoCats.change('ranking-category','Women');
 check(twoCats.html.includes('<option value="latest">3 Jan 2026</option>')&&!twoCats.html.includes('value="2026-02-03"')&&rankTable(twoCats.html).includes('#7')&&!rankTable(twoCats.html).includes('#15'),'Another category is named by the date of its own newest list');
 twoCats.change('ranking-category','all');
 check(rankTable(twoCats.html).includes('#15')&&!rankTable(twoCats.html).includes('#7'),'A category that no longer exists falls back to the first one');
}
const search=render('players',sample);
for(const query of ['γιωργος','giorgos','George']){search.search(query);check(search.html.includes('Γιώργος Παίκτης')&&!search.html.includes('Player Two'),'Greek/Latin/alias search: '+query)}
check(!render('home',sample,'en').html.includes('Competitions in this sample')&&!render('home',sample,'en').html.includes('class="info-grid"')&&render('about',sample,'en').html.includes('<h3>Every result retains a source link and is checked before publication.</h3>'),'The notes on sources and how the site is built are on About, not on the home page');
// On a phone the menu is wider than the screen: the current page's item is brought into view, and a fade
// marks each side that holds more items, moving as the menu is scrolled and the window resized.
{
const classes=new Set(),active={offsetLeft:400,offsetWidth:80};
const bar={id:'main-nav',scrollWidth:600,clientWidth:300,scrollLeft:0,offsetLeft:0,classList:{toggle(name,on){if(on)classes.add(name);else classes.delete(name)}},querySelector(sel){return sel==='.navlink.active'?active:null}};
const view=render('events',sample,'en',undefined,{source:script});
const handlers={},container={innerHTML:''};
vm.runInNewContext(script,{document:{referrer:'',documentElement:{lang:'el'},getElementById(id){return id==='site-data'?{textContent:JSON.stringify(sample)}:id==='app'?container:id==='main-nav'?bar:null},addEventListener(name,fn){handlers[name]=fn}},
 window:{addEventListener(name,fn){handlers['window:'+name]=fn},scrollTo(){}},localStorage:{getItem(){return 'en'},setItem(){}},location:{hash:'#events'},Intl,URL,encodeURIComponent,decodeURIComponent,console},{timeout:5000});
check(view.html.includes('id="main-nav"')&&bar.scrollLeft===290&&classes.has('more-left')&&classes.has('more-right'),'The current item is scrolled to the middle of a narrow menu, with a fade on each side');
bar.scrollLeft=300;handlers.scroll({target:bar});
check(classes.has('more-left')&&!classes.has('more-right'),'Scrolled to its end, the menu fades on the left only');
bar.scrollWidth=300;handlers['window:resize']();
check(!classes.has('more-left')&&!classes.has('more-right'),'A menu that fits has no fade');
}
// The dark theme gives every colour of the light one a value of its own. It is written twice, for
// the system's choice and for the visitor's own, and the two say the same, value for value.
{
const css=fs.readFileSync(path.join(root,'src','style.css'),'utf8');
const body=from=>css.slice(css.indexOf('{',from)+1,css.indexOf('}',from));
const tokens=text=>new Map([...text.matchAll(/(--[a-z0-9-]+):([^;]+?)\s*(?:;|$)/g)].map(m=>[m[1],m[2].trim()]));
const lightAt=css.indexOf(':root{'),mediaAt=css.indexOf('@media (prefers-color-scheme:dark){'),systemAt=css.indexOf(':root:not([data-theme="light"]){',mediaAt),chosenAt=css.indexOf('\n:root[data-theme="dark"]{');
const light=tokens(body(lightAt)),system=tokens(body(systemAt)),chosen=tokens(body(chosenAt));
const colours=[...light].filter(([,value])=>value.startsWith('#')).map(([name])=>name);
const missing=colours.filter(name=>!system.has(name)&&name!=='--gold');
check(mediaAt>0&&systemAt>mediaAt&&colours.length>30&&!missing.length,'Every colour token has a dark value: '+missing.join(', '));
const differing=[...new Set([...system.keys(),...chosen.keys()])].filter(name=>system.get(name)!==chosen.get(name));
check(chosenAt>systemAt&&system.size>40&&!differing.length&&body(systemAt).includes('color-scheme:dark')&&body(chosenAt).includes('color-scheme:dark'),'The dark theme a visitor chooses is the one the system setting gives: '+differing.join(', '));
// The components restyled in the dark are restyled the same way under both.
const rules=prefix=>css.split('\n').map(line=>line.trim()).filter(line=>line.startsWith(prefix+' ')).map(line=>line.slice(prefix.length+1)).sort().join('\n');
check(rules(':root:not([data-theme="light"])').split('\n').length===4&&rules(':root:not([data-theme="light"])')===rules(':root[data-theme="dark"]'),'Both dark themes restyle the same components');
check(!/@media \(prefers-color-scheme:dark\)\{\s*:root\{/.test(css),'A visitor who chose light is not given the system\'s dark theme');
// The grey tag ("Scheduled", a competition of unchecked type) is small text on its own soft fill:
// it keeps the 4.5:1 contrast of WCAG 1.4.3 in both themes. In light it was 4.29:1 until 1.20.1.
const luminance=hex=>{const [r,g,b]=[1,3,5].map(at=>parseInt(hex.slice(at,at+2),16)/255).map(v=>v<=0.03928?v/12.92:Math.pow((v+0.055)/1.055,2.4));return 0.2126*r+0.7152*g+0.0722*b;};
const contrast=(a,b)=>{const [hi,lo]=[luminance(a),luminance(b)].sort((x,y)=>y-x);return (hi+0.05)/(lo+0.05);};
check(Math.abs(contrast('#000000','#ffffff')-21)<1e-9&&Math.abs(contrast('#63747a','#eef1f2')-4.29)<0.005,'The contrast of two colours is worked out as WCAG defines it');
for(const [theme,set] of [['light',light],['dark',system]]){
 const ratio=contrast(set.get('--kind-unchecked-text'),set.get('--kind-unchecked-soft'));
 check(ratio>=4.5,`The grey tag's text has enough contrast on its fill in the ${theme} theme: ${ratio.toFixed(2)}:1`);
}
check(/\.tag\.is-planned\{background:var\(--kind-unchecked-soft\);color:var\(--kind-unchecked-text\)\}/.test(css)&&/\.tag\.kind-unchecked\{background:var\(--kind-unchecked-soft\);color:var\(--kind-unchecked-text\)\}/.test(css),'The grey tags take their text and fill from the two tokens that were checked');
}
// The light/dark button: automatic (the system's setting) unless the visitor chooses, the choice kept
// in the browser under its own key and written on the root element; automatic removes both.
{
const page=(held,dark,lang='en')=>{
 const attrs={},store={held,getItem:key=>key==='tt_lang'?lang:Object.prototype.hasOwnProperty.call(held,key)?held[key]:null,setItem(key,value){held[key]=String(value)},removeItem(key){delete held[key]}};
 const view=render('home',sample,lang,undefined,{localStorage:store,matchMedia:query=>({matches:dark&&query==='(prefers-color-scheme: dark)'})});
 view.context.document.documentElement.setAttribute=(name,value)=>{attrs[name]=value};view.context.document.documentElement.removeAttribute=name=>{delete attrs[name]};
 return {view,attrs,held,mode:()=>(view.html.match(/id="theme-switch" class="lang theme" data-theme-mode="([a-z]+)"/)||[])[1],label:()=>(view.html.match(/id="theme-switch"[^>]*aria-label="([^"]*)"/)||[])[1]};
};
const a=page({},false);
check(a.mode()==='auto'&&a.label()==='Change appearance (now: automatic, same as your device)'&&a.view.html.includes('</nav><button id="lang-switch" class="lang"')&&/id="lang-switch"[^>]*>[^<]*<\/button><button id="theme-switch"/.test(a.view.html),'The appearance button follows the language switch and starts on automatic');
a.view.click('theme-switch');
check(a.mode()==='dark'&&a.held.tt_theme==='dark'&&a.attrs['data-theme']==='dark'&&a.label()==='Change appearance (now: dark)','On a light system the first press chooses dark and keeps the choice');
a.view.click('theme-switch');
check(a.mode()==='light'&&a.held.tt_theme==='light'&&a.attrs['data-theme']==='light','The second press chooses light');
a.view.click('theme-switch');
check(a.mode()==='auto'&&!('tt_theme' in a.held)&&!('data-theme' in a.attrs),'The third press returns to automatic and removes the choice');
const b=page({},true,'el');b.view.click('theme-switch');
check(b.mode()==='light'&&b.held.tt_theme==='light'&&b.label()==='Αλλαγή εμφάνισης (τώρα: φωτεινή)','On a dark system the first press chooses light');
b.view.click('theme-switch');b.view.click('theme-switch');
check(b.mode()==='auto'&&!('tt_theme' in b.held),'And the third returns to automatic there too');
check(page({tt_theme:'dark'},false).mode()==='dark'&&page({tt_theme:'light'},true).mode()==='light','A kept choice is used on the next visit, whatever the system says');
check(['en','yes','auto','DARK','',' dark','{}'].every(junk=>page({tt_theme:junk},false).mode()==='auto')&&render('home',sample,'en').html.includes('data-theme-mode="auto"'),'Any other kept value means automatic');
const kept=page({tt_follow:'{"players":["p1"],"clubs":[]}'},false);kept.view.click('theme-switch');kept.view.click('lang-switch');
check(kept.held.tt_follow==='{"players":["p1"],"clubs":[]}'&&kept.held.tt_theme==='dark'&&kept.held.tt_lang==='el'&&kept.mode()==='dark','The choice is kept apart from the language and the followed list, and outlasts a change of language');
const blocked=render('home',sample,'en',undefined,{localStorage:{getItem(){throw new Error('blocked')},setItem(){throw new Error('blocked')},removeItem(){throw new Error('blocked')}}});
blocked.click('theme-switch');
check(blocked.html.includes('data-theme-mode="dark"'),'With storage blocked the button still changes the page for this visit');
// The page's head applies a kept choice before the stylesheet paints, and accepts only the two values.
const template=fs.readFileSync(path.join(root,'src','template.html'),'utf8'),head=template.slice(0,template.indexOf('</head>'));
const early=(head.match(/<script>([^<]*)<\/script>/)||[])[1]||'';
const paint=(value,broken)=>{const set={};vm.runInNewContext(early,{localStorage:{getItem(key){if(broken)throw new Error('blocked');return key==='tt_theme'?value:null}},document:{documentElement:{setAttribute(name,v){set[name]=v}}}});return set['data-theme']};
check(early&&head.indexOf('<script>')<head.indexOf('<style>')&&paint('dark')==='dark'&&paint('light')==='light'&&paint('en')===undefined&&paint(null)===undefined&&paint('dark',true)===undefined,'The head sets a kept light or dark choice before the styles, and nothing for any other value');
}
const switcher=render('home');switcher.click('lang-switch');
check(switcher.context.document.documentElement.lang==='en','HTML language switched');
check(switcher.html.includes('Competitions'),'Actual rerender in English');
check(render('club/c1',sample,'en').html.includes('Team fixture statistics'),'Club statistics rendered');
// Athletes and clubs share one menu item; the Athletes and Clubs pages switch between the two, and the
// Competitions page carries no switch.
{
const nav=html=>(html.split('aria-label="Main navigation">')[1]||'').split('</nav>')[0];
const clubsPage=render('clubs',sample,'en').html,playersPage=render('players',sample,'en').html,clubPage=render('club/c1',sample,'en').html;
check(!nav(clubsPage).includes('href="#clubs"')&&(nav(clubsPage).match(/class="navlink/g)||[]).length===6,'The menu has one item for athletes and clubs');
check(nav(clubsPage).includes('<a href="#players" class="navlink active ">Players</a>')&&nav(clubPage).includes('<a href="#players" class="navlink active ">Players</a>')&&nav(render('player/p1',sample,'en').html).includes('<a href="#players" class="navlink active ">'),'That item is marked on athlete and club pages alike');
check(clubsPage.includes('<a class="seg-btn " href="#players" >Players</a><a class="seg-btn active" href="#clubs" aria-current="page">Clubs</a>')&&playersPage.includes('<a class="seg-btn active" href="#players" aria-current="page">Players</a><a class="seg-btn " href="#clubs" >Clubs</a>'),'The Athletes and Clubs pages switch between each other');
check(!render('events',sample,'en').html.includes('class="seg-btn'),'The Competitions page has no switch');
check(render('clubs',sample).html.includes('>Σωματεία</a></div>')&&!nav(render('clubs',sample).html).includes('>Σωματεία<'),'In Greek too');
check(!nav(clubsPage).includes('lang-switch')&&!nav(clubsPage).includes('search-open')&&clubsPage.includes('</nav><button id="search-open" class="lang theme find"')&&clubsPage.includes('</button><button id="lang-switch" class="lang"'),'The search button and the language switch sit beside the menu, not in it, so they stay in view when the menu scrolls');
}
// What a club label rests on. The label is read from a ranking list, and the source shows a list with
// the club it holds when the list is asked for, so the list's date does not date the club: the profile
// names the list instead of printing a bare date, and a club's athletes are not headed as a roster.
{
const labelled=structuredClone(sample);labelled.players[0].club_as_of='2026-10-01';
labelled.clubs.push({id:'c3',name:'Quiet Club'});labelled.players.push({id:'p3',name:'No Club',club_as_of:'2026-10-01'},{id:'p4',name:'Quiet One',club_id:'c3',club_as_of:'2026-10-30'});
const chipEn=render('player/p1',labelled,'en').html,chipEl=render('player/p1',labelled,'el').html;
check(chipEn.includes('<span>♧ Test Club · ranking list of 1 Oct 2026</span>')&&!chipEn.includes('Test Club · 1 Oct 2026'),'The profile names the ranking list the club was read from, not a bare date');
check(chipEn.includes('</div><p class="chip-note">The club is the one the source showed on that list when it was collected; it is not a membership record.</p>'),'Under the chips the profile says what the club label is');
check(chipEl.includes('<span>♧ Test Club · λίστα κατάταξης 1 Οκτ 2026</span>')&&chipEl.includes('<p class="chip-note">Το σωματείο είναι αυτό που έδειχνε η πηγή σε αυτή τη λίστα όταν συλλέχθηκε· δεν είναι μητρώο μελών.</p>'),'The Greek profile says the same of the club');
const clubless=render('player/p3',labelled,'en').html,undated=render('player/p1',sample,'en').html;
check(clubless.includes('<span>♧ —</span>')&&!clubless.includes('chip-note')&&!clubless.includes('ranking list of'),'An athlete without a club is given no list and no note');
check(undated.includes('<span>♧ Test Club</span>')&&!undated.includes('chip-note'),'A club without the date of its list stands alone');
const fielded={...labelled,club_players:{c1:[['ttscore-777','p1',2,1]]}};
const listedEn=render('club/c1',fielded,'en').html,listedEl=render('club/c1',fielded,'el').html;
check(listedEn.includes('<h3>Athletes listed with this club on ranking lists · 1</h3>')&&!listedEn.includes('latest imported snapshot'),'A club\'s athletes are headed as those the ranking lists name with it, not as a roster');
check(listedEn.includes('</div><p class="source-note listed-note">The club the source showed for each athlete on a ranking list when that list was collected (the profile names the list). Not a membership record. The athletes here are the same for every season chosen above; who played for the club in a season is under &quot;Players in team matches&quot;, from match sheets.</p><div class="white-panel">'),'The note says the list is neither a membership record nor a roster of the season chosen');
check(listedEl.includes('<h3>Αθλητές με αυτό το σωματείο στις λίστες κατάταξης · 1</h3>')&&listedEl.includes('<p class="source-note listed-note">Το σωματείο που έδειχνε η πηγή για κάθε αθλητή σε λίστα κατάταξης όταν αυτή συλλέχθηκε (τη λίστα ονομάζει το προφίλ του). Δεν είναι μητρώο μελών. Οι αθλητές εδώ είναι οι ίδιοι για κάθε περίοδο που επιλέγεται παραπάνω· ποιοι αγωνίστηκαν για το σωματείο σε μια περίοδο δείχνει, από τα φύλλα αγώνα, η ενότητα «Αθλητές σε ομαδικούς αγώνες».</p>')&&!listedEl.includes('στιγμιότυπο'),'The Greek club page says the same');
check(listedEn.includes('<h3>Players in team matches · 1</h3>'),'The section the note names is on the page');
const unfieldedEn=render('club/c1',labelled,'en').html,unfieldedEl=render('club/c1',labelled,'el').html;
check(unfieldedEn.includes('id="club-season"')&&!unfieldedEn.includes('<h3>Players in team matches')&&unfieldedEn.includes('Not a membership record. The athletes here are the same for every season chosen above.</p>')&&!unfieldedEn.includes('who played for the club'),'With no team-players section for the season chosen, the note does not send the reader to one');
check(unfieldedEl.includes('Δεν είναι μητρώο μελών. Οι αθλητές εδώ είναι οι ίδιοι για κάθε περίοδο που επιλέγεται παραπάνω.</p>')&&!unfieldedEl.includes('ποιοι αγωνίστηκαν'),'The Greek note does the same');
const quietClub=render('club/c3',labelled,'en').html;
check(!quietClub.includes('id="club-season"')&&quietClub.includes('Not a membership record.</p>')&&!quietClub.includes('season chosen above'),'A club with no season to choose is not told about one');
check(!render('club/c2',{...labelled,players:labelled.players.filter(p=>p.club_id!=='c2')},'en').html.includes('listed-note'),'A club no athlete is listed with carries no note');
}
// The label follows the newest ranking lists. The club kept with an athlete was read from a list once;
// where the athlete's rows on each category's newest list name one club the archive knows, every place
// that shows the athlete's club takes that club, and the profile dates it with that list.
{
const listRow=(player_id,category,date,club_id)=>({id:`r-${player_id}-${category}-${date}`,player_id,category,date,rank:5,points:50,club_id,source_url:'https://app.ttscore.io/test'});
const moved=structuredClone(sample);
moved.clubs.push({id:'c3',name:'Third Club'});moved.players[0].club_as_of='2026-10-01';
moved.rankings=[listRow('p1','Άνδρες','2026-10-01','c1'),listRow('p1','Άνδρες','2026-10-30','c2')];
const movedEn=render('player/p1',moved,'en').html,movedEl=render('player/p1',moved,'el').html;
check(movedEn.includes('<span>♧ Other Club · ranking list of 30 Oct 2026</span>')&&!movedEn.includes('♧ Test Club'),'The profile takes the club from the athlete\'s newest ranking list, with that list\'s date');
check(movedEl.includes('<span>♧ Other Club · λίστα κατάταξης 30 Οκτ 2026</span>'),'The Greek profile takes the same club and list');
const journeyLine=html=>(html.match(/<div class="stat-row"><span><a class="text-link" href="#club\/([^"]*)">[^<]*<\/a><span class="smallmuted journey-under">newest ranking list<\/span><\/span><span>([^<]*)<\/span><\/div>/)||[]).slice(1).join();
check(journeyLine(movedEn)==='c2,30 Oct 2026','The header and the journey\'s newest ranking list line name the same club and list');
const leftClub=render('club/c1',moved,'en').html,joinedClub=render('club/c2',moved,'en').html;
check(leftClub.includes('<h3>Athletes listed with this club on ranking lists · 0</h3>')&&!leftClub.includes('#player/p1')&&joinedClub.includes('<h3>Athletes listed with this club on ranking lists · 2</h3>')&&joinedClub.includes('#player/p1'),'The athlete is listed on the page of the club the newest list names, not of the kept one');
const movedList=render('players',moved,'en').html,movedDuel=render('h2h/p1',moved,'en').html;
check(movedList.includes('<div class="listmeta">Other Club</div>')&&!movedList.includes('<div class="listmeta">Test Club'),'The latest list on the Athletes page shows the club that list names');
check(movedDuel.includes('<div class="listmeta">Other Club</div>')&&!movedDuel.includes('Test Club'),'Head to head shows the same club');
const movedHome=render('home',moved,'en');movedHome.handlers.input({target:{id:'search-home',value:'giorgos',matches(){return true}}});
check(/class="search-hit" href="#player\/p1"[^>]*>(?:(?!<\/a>).)*Other Club/.test(movedHome.html)&&!/class="search-hit" href="#player\/p1"[^>]*>(?:(?!<\/a>).)*Test Club/.test(movedHome.html),'The home search shows the same club');
const followedMoved=render('home',moved,'en',undefined,{localStorage:{getItem:key=>key==='tt_lang'?'en':key==='tt_follow'?'{"players":["p1"],"clubs":[]}':null,setItem(){}}}).html;
const strip=followedMoved.slice(followedMoved.indexOf('<section class="digest following"')).split('<section class="digest" aria-labelledby="digest-title">')[0];
check(strip.includes('#player/p1')&&strip.includes('Other Club')&&!strip.includes('Test Club'),'The strip of followed athletes shows the same club');
// Where the newest lists do not settle on one known club, the kept label stands with its own list.
const header=html=>(html.match(/<span>♧ ([^<]*)<\/span>/)||[])[1];
const withLists=(...rows)=>{const data=structuredClone(moved);data.rankings=rows;return data;};
check(header(render('player/p1',withLists(listRow('p1','Άνδρες','2026-10-30','c2'),listRow('p1','Έφηβοι','2026-10-30','c3')),'en').html)==='Test Club · ranking list of 1 Oct 2026','Newest lists that name two clubs leave the kept club, with its own list');
check(header(render('player/p1',withLists(listRow('p1','Άνδρες','2026-10-30','')),'en').html)==='Test Club · ranking list of 1 Oct 2026'&&header(render('player/p1',withLists(listRow('p1','Άνδρες','2026-10-30','club-nobody-knows')),'en').html)==='Test Club · ranking list of 1 Oct 2026','A newest list without a club the archive knows leaves the kept club');
check(header(render('player/p1',withLists(),'en').html)==='Test Club · ranking list of 1 Oct 2026','An athlete on no list keeps the club');
check(header(render('player/p1',withLists(listRow('p1','Άνδρες','2026-10-30','c2'),listRow('p1','Έφηβοι','2026-11-05','')),'en').html)==='Other Club · ranking list of 30 Oct 2026','The date is that of the list that names the club, never of another list');
check(header(render('player/p1',withLists(listRow('p1','Άνδρες','2026-08-01','c3'),listRow('p1','Άνδρες','2026-10-30','c2'),listRow('p1','Έφηβοι','2026-08-01','c3'),listRow('p1','Έφηβοι','2026-10-30','c2')),'en').html)==='Other Club · ranking list of 30 Oct 2026','Only each category\'s newest list counts, and several that agree give one club');
// An athlete the archive holds without a club is not given one by a list.
const unlabelled=withLists(listRow('p3','Άνδρες','2026-10-30','c2'));unlabelled.players.push({id:'p3',name:'New Entry'});
const newEntry=render('player/p3',unlabelled,'en').html;
check(newEntry.includes('<span>♧ —</span>')&&!newEntry.includes('chip-note')&&!render('club/c2',unlabelled,'en').html.includes('#player/p3'),'An athlete held without a club gains none from a ranking list, on the profile or on a club page');
}
const unsafe=structuredClone(sample);unsafe.players[0].name='<img src=x onerror=alert(1)>';
check(!render('player/p1',unsafe).html.includes('<img src=x'),'Names are HTML escaped');
// Players opens on the men's list; "All players" follows official positions, then imported matches.
const listed=structuredClone(db);
listed.players=[['a','Man Second'],['b','Man First'],['c','Woman First'],['d','Unranked Busy'],['e','Unranked Idle'],['f','Unranked Quiet']].map(([id,name])=>({id,name}));
listed.rankings=[['a','Άνδρες',2],['b','Άνδρες',1],['c','Γυναίκες',1]].map(([player_id,category,rank])=>({id:'r-'+player_id,player_id,category,date:'2026-10-01',rank,points:100-rank,source_url:'https://app.ttscore.io/test'}));
listed.matches=[{id:'lm1',event_id:'ttscore-777',date:'2026-02-03',player1_id:'d',player2_id:'f',winner_id:'d',score1:3,score2:0,status:'completed',source_url:'https://app.ttscore.io/test'},
 {id:'lm2',event_id:'ttscore-777',date:'2026-02-04',player1_id:'d',player2_id:'a',winner_id:'a',score1:0,score2:3,status:'completed',source_url:'https://app.ttscore.io/test'}];
const order=(view,...names)=>{const at=names.map(n=>view.html.indexOf('>'+n+'<'));return at.every((v,i)=>v>=0&&(i===0||v>at[i-1]));};
const absent=(view,...names)=>names.every(n=>!view.html.includes('>'+n+'<'));
const roster=render('players',listed,'en');
check(order(roster,'Man First','Man Second')&&absent(roster,'Woman First','Unranked Busy')&&roster.html.includes('id="roster-tab-1" class="subtab active"'),'Players opens on the men\'s official list, in ranking order');
roster.click('roster-tab-0');
check(order(roster,'Man First','Woman First','Man Second','Unranked Busy','Unranked Quiet','Unranked Idle')&&roster.html.includes('<option value="rank" selected>'),'All players are listed by official position, men before women at the same position, then unranked athletes by matches');
roster.change('roster-sort','played');
check(order(roster,'Unranked Busy','Man Second','Unranked Quiet'),'All players can still be sorted by matches played');
roster.click('roster-tab-2');
check(order(roster,'Woman First')&&absent(roster,'Man First','Unranked Busy')&&roster.html.includes('<option value="rank" selected>'),'Choosing a list resets the sort to its ranking order');
const rosterSearch=render('players',listed,'en');rosterSearch.search('woman');
check(order(rosterSearch,'Woman First')&&rosterSearch.html.includes('id="roster-tab-0" class="subtab active"'),'Searching before choosing a list covers every athlete, not only the men\'s list');
rosterSearch.search('');
check(order(rosterSearch,'Man First','Man Second')&&absent(rosterSearch,'Woman First'),'Clearing the search returns to the men\'s list');
const chosen=render('players',listed,'en');chosen.click('roster-tab-1');chosen.search('woman');
check(absent(chosen,'Woman First'),'A search inside a chosen list stays inside it');
chosen.context.location.hash='#rankings';chosen.handlers.hashchange();chosen.context.location.hash='#players';chosen.handlers.hashchange();
check(order(chosen,'Man First','Man Second')&&absent(chosen,'Woman First'),'Coming back to Players opens the men\'s list again');
// Category tabs, and past snapshots chosen by year and month.
const history=structuredClone(listed);
history.clubs=[{id:'cOld',name:'Old Club'}];
history.rankings=history.rankings.concat([['a',1,'2025-12-01'],['b',2,'2025-12-01'],['a',3,'2026-10-30'],['b',4,'2026-10-30']].map(([player_id,rank,date])=>({id:`r-${player_id}-${date}`,player_id,category:'Άνδρες',date,rank,points:100-rank,club_id:date==='2025-12-01'?'cOld':'',source_url:'https://app.ttscore.io/test'})));
const months=render('players',history,'en');
check(order(months,'Man Second','Man First')&&months.html.includes('Άνδρες · 30 Oct 2026')&&months.html.includes('<option value="2026-10-30" selected>October · 30</option>')&&months.html.includes('>October · 1</option>')&&months.html.includes('<option value="2025" >2025</option>')&&!months.html.includes('id="roster-latest"'),'A list opens on its latest snapshot; two snapshots in one month show their day');
months.change('roster-month','2026-10-01');
check(order(months,'Man First','Man Second')&&months.html.includes('Άνδρες · 1 Oct 2026')&&months.html.includes('id="roster-latest"'),'Choosing a month lists that snapshot');
months.search('first');check(order(months,'Man First')&&absent(months,'Man Second','Woman First'),'A search inside a past snapshot stays inside it');months.search('');
months.change('roster-year','2025');
check(order(months,'Man Second','Man First')&&months.html.includes('<option value="2025-12-01" selected>December</option>')&&months.html.includes('Old Club'),'Choosing a year opens its newest snapshot, with the clubs that list gave');
months.click('roster-latest');check(months.html.includes('Άνδρες · 30 Oct 2026')&&!months.html.includes('Old Club'),'The latest snapshot is one click away');
months.change('roster-month','2026-10-01');months.click('roster-tab-2');
check(order(months,'Woman First')&&absent(months,'Man First')&&months.html.includes('Γυναίκες · 1 Oct 2026'),'Another tab opens on its own latest snapshot');
months.click('roster-tab-1');months.change('roster-month','2026-10-01');months.context.location.hash='#home';months.handlers.hashchange();months.context.location.hash='#players';months.handlers.hashchange();
check(months.html.includes('Άνδρες · 30 Oct 2026'),'Coming back to Athletes opens the latest snapshot again');
check(render('players',history,'el').html.includes('>Οκτώβριος · 30</option>'),'Greek month names stand alone');
// A chosen tab names the category and the list title its date, so the rows repeat neither; all athletes together still say which list each position is from.
{
const tabbed=render('players',history,'en');
check(tabbed.html.includes('<span class="list-title">Άνδρες · 30 Oct 2026</span>')&&!/<div class="points">[^]*?<span class="smalltext">Άνδρες/.test(tabbed.html),'A category tab does not repeat its category and date on every row');
tabbed.click('roster-tab-0');
check(/<div class="points"><b>[^<]*<\/b><span class="smalltext">Άνδρες · 30 Oct 2026<\/span>/.test(tabbed.html),'All athletes together still name the list of each position');
}
// A past list's clubs are what the source showed when the list was collected, so the list says so.
{
const pastClubs=render('players',history,'en');
check(!pastClubs.html.includes('roster-note'),'The latest list carries no note about its clubs');
pastClubs.change('roster-year','2025');
check(pastClubs.html.includes('</div><p class="source-note roster-note">Clubs on a past list are the ones the source showed when the list was collected, after its date: they do not say which club an athlete was with on that date. Each athlete&#39;s profile lists clubs by season, from match sheets.</p><div class="player-list is-roster">')&&pastClubs.html.includes('Old Club'),'A past list says its clubs are those shown when it was collected, not those of its date');
pastClubs.search('nobody');check(!pastClubs.html.includes('roster-note'),'A past list with no row to show carries no note');pastClubs.search('');
pastClubs.click('roster-latest');check(!pastClubs.html.includes('roster-note'),'Back on the latest list the note is gone');
pastClubs.click('roster-tab-0');check(!pastClubs.html.includes('roster-note'),'All athletes together are no past list');
const pastClubsEl=render('players',history,'el');pastClubsEl.change('roster-year','2025');
check(pastClubsEl.html.includes('<p class="source-note roster-note">Τα σωματεία σε παλαιότερη λίστα είναι αυτά που έδειχνε η πηγή όταν συλλέχθηκε η λίστα, μετά την ημερομηνία της: δεν λένε σε ποιο σωματείο ήταν ο αθλητής εκείνη την ημερομηνία. Σωματεία ανά περίοδο, από τα φύλλα αγώνα, δίνει το προφίλ κάθε αθλητή.</p>'),'The Greek past list says the same');
// The Rankings page follows the same club rule as Athletes: the newest list's label, or on a past list its own rows, with the note.
const rankClubs=render('rankings',history,'en');
check(!rankClubs.html.includes('Old Club')&&!rankClubs.html.includes('rank-note'),'The latest ranking list shows no past club and no note');
rankClubs.change('ranking-date','2025-12-01');
check(rankTable(rankClubs.html).includes('<div class="listmeta">Old Club</div>')&&rankClubs.html.includes('<p class="source-note rank-note">Clubs on a past list are the ones the source showed'),'A past ranking list shows the clubs its rows carry and says they are not those of its date');
}
// Movement since the category's previous list, on the Rankings table and the Athletes list.
const moves=structuredClone(listed);
moves.rankings=[['a',1,3],['b',2,2],['c',3,0],['d',4,undefined]].map(([player_id,rank,previous_rank])=>({id:'mv-'+player_id,player_id,category:'Άνδρες',date:'2026-10-30',rank,points:1,source_url:'https://app.ttscore.io/test',...(previous_rank===undefined?{}:{previous_rank})}));
const moveTable=render('rankings',moves,'en');
check(moveTable.html.includes('<th scope="col">Change</th>')&&moveTable.html.includes('class="move up" title="Up 2 places since the previous list (#3)"><span aria-hidden="true">▲2</span>')&&moveTable.html.includes('class="move same"')&&moveTable.html.includes('<span aria-hidden="true">NEW</span>')&&(moveTable.html.match(/class="move /g)||[]).length===3,'Rankings show places moved since the previous list, new entries, and nothing without an earlier list');
const moveRoster=render('players',moves,'el');
check(moveRoster.html.includes('<div class="rank-num">1<span class="move up" title="2 θέσεις πάνω από την προηγούμενη λίστα (#3)">')&&moveRoster.html.includes('<span aria-hidden="true">ΝΕΟΣ</span>'),'The Athletes list shows the movement under each position');
const moveDown=structuredClone(moves);moveDown.rankings[0].previous_rank=0;moveDown.rankings[1].previous_rank=1;
check(render('rankings',moveDown,'en').html.includes('<span aria-hidden="true">▼1</span><span class="sr-only">Down 1 place since the previous list (#1)</span>'),'A drop is shown with its own wording');
// The Athletes list grows in place: 200 rows, then "Load more" or "Show all".
const many=structuredClone(db);many.players=Array.from({length:450},(_,i)=>({id:'p'+i,name:'Player '+String(i).padStart(3,'0')}));
const steps={state:null,replaceState(s){this.state=s}};
const paging=render('players',many,'en',undefined,{history:steps});
check(paging.html.includes('>Player 199<')&&!paging.html.includes('>Player 200<')&&paging.html.includes('1–200 / 450')&&paging.html.includes('id="roster-more"')&&paging.html.includes('Show all · 450'),'The Athletes list starts with 200 rows and offers more');
paging.click('roster-more');
check(paging.html.includes('>Player 000<')&&paging.html.includes('>Player 399<')&&!paging.html.includes('>Player 400<')&&paging.html.includes('1–400 / 450'),'Load more adds the next 200 below the rows already listed');
check(steps.state&&steps.state.roster&&steps.state.roster.shown===400,'How far the list has grown is kept in the history entry');
paging.click('roster-all');
check(paging.html.includes('>Player 449<')&&!paging.html.includes('id="roster-more-bar"')&&paging.html.includes('1–450 / 450'),'Show all lists everyone and removes the buttons');
paging.search('Player 00');check(paging.html.includes('>Player 000<')&&paging.html.includes('1–10 / 10')&&!paging.html.includes('id="roster-more"'),'A search starts the list over');
paging.search('');check(paging.html.includes('1–200 / 450'),'Clearing the search starts again from 200 rows');
// Back from a profile returns to the list as it was; a new visit to Athletes starts fresh.
steps.state={roster:{cat:'',date:'',sort:'name',query:'',shown:400,y:5000}};
let scrolled=null;paging.context.window.scrollTo=o=>{scrolled=o.top};
paging.context.location.hash='#player/p1';paging.handlers.hashchange();paging.context.location.hash='#players';paging.handlers.hashchange();
check(paging.html.includes('>Player 399<')&&paging.html.includes('<option value="name" selected>')&&scrolled===5000,'Back to Athletes restores the rows listed, the sort and the scroll position');
steps.state=null;paging.context.location.hash='#home';paging.handlers.hashchange();paging.context.location.hash='#players';paging.handlers.hashchange();
check(paging.html.includes('1–200 / 450')&&scrolled===0,'A new visit to Athletes starts at the top with 200 rows');
// Every other page keeps its place the same way. Competitions: the season chosen and the scroll are
// saved in the history entry when a link is followed, and Back restores both, at once.
{
const trail={state:null,replaceState(s){this.state=s}};
const list=render('events',sample,'en',undefined,{history:trail});
let jump=null;list.context.window.scrollTo=o=>{jump=o};
const options=[...list.html.matchAll(/<option value="([^"]+)"[^>]*>/g)].map(m=>m[1]).filter(v=>/^\d{4}-\d{2}$/.test(v));
const first=options[0],other=options[options.length-1],shows=season=>list.html.includes(`<option value="${season}" selected>`);
list.change('season-filter',other);list.context.window.scrollY=1800;
list.handlers.click({target:{closest(sel){return sel==='a[href]'?{}:null}}});
const saved=trail.state;
check(options.length>1&&shows(other)&&saved&&saved.place&&saved.place.hash==='#events'&&saved.place.y===1800&&saved.place.s.season===other&&!saved.roster,'Following a link saves the page\'s filters and scroll in its history entry');
trail.state=null;list.context.location.hash='#event/ttscore-1';list.handlers.hashchange();
check(jump&&jump.top===0&&jump.behavior==='instant','A page opened from a link starts at the top at once, without sliding there');
trail.state=saved;list.context.location.hash='#events';jump=null;list.handlers.hashchange();
check(shows(other)&&jump&&jump.top===1800&&jump.behavior==='instant','Back to Competitions restores the season and the scroll position');
trail.state=null;list.context.location.hash='#home';list.handlers.hashchange();list.context.location.hash='#events';list.handlers.hashchange();
check(shows(first)&&jump.top===0,'A new visit to Competitions starts on the newest season, at the top');
trail.state={place:{hash:'#rankings',y:900,s:{season:other}}};list.context.location.hash='#about';list.handlers.hashchange();list.context.location.hash='#events';list.handlers.hashchange();
check(shows(first)&&jump.top===0,'A place saved for another address is not used');
trail.state={place:{hash:'#events',y:'far',s:{season:7,page:'x',withResults:'no',query:null}}};list.context.location.hash='#about';list.handlers.hashchange();list.context.location.hash='#events';list.handlers.hashchange();
check(shows(first)&&jump.top===0&&list.html.includes('id="results-only" checked'),'Saved values of the wrong kind are ignored');
trail.state={place:{hash:'#events',y:40,s:{season:'1999-00',page:99}}};list.context.location.hash='#about';list.handlers.hashchange();list.context.location.hash='#events';list.handlers.hashchange();
check(shows(first)&&jump.top===40&&list.html.includes('class="event-row"'),'A season or page number that no longer exists falls back to what the page offers');
check(!/behavior:'(?:auto|smooth)'/.test(script),'No move to the top is left to slide there');
// Rankings keeps its category, which a page change does not reset, and its scroll.
const board=render('rankings',history,'en',undefined,{history:trail});
board.context.window.scrollTo=o=>{jump=o};trail.state=null;
board.context.window.scrollY=640;board.handlers.click({target:{closest(sel){return sel==='a[href]'?{}:null}}});
check(trail.state.place.hash==='#rankings'&&trail.state.place.y===640&&typeof trail.state.place.s.rankCategory==='string','Rankings saves its place too');
const held=trail.state;trail.state=null;board.context.location.hash='#player/a';board.handlers.hashchange();
trail.state=held;board.context.location.hash='#rankings';board.handlers.hashchange();
check(jump.top===640&&board.html.includes('Rankings'),'Back to Rankings returns to the row it was on');
}
const pairSample=structuredClone(sample);
pairSample.doubles=[{id:'d1',event_id:'ttscore-777',date:'2026-02-03',side1_name:'A / B',side2_name:'C / D',winner_side:'1',score1:3,score2:0,games:[[11,5],[11,5],[11,5]],status:'completed',identity_status:'source_pair_labels_only',source_url:'https://app.ttscore.io/test'}];
const doublesView=render('event/ttscore-777',pairSample,'en');
check(doublesView.html.includes('id="tab-doubles"')&&!doublesView.html.includes('A / B'),'Doubles have their own event tab');
doublesView.click('tab-doubles');
check(doublesView.html.includes('A / B'),'Doubles results visible on tournament');
check(doublesView.html.includes('individual identities unresolved'),'Unresolved pair identities disclosed');
check(render('player/p1',pairSample,'en').html.includes('100%'),'Doubles do not affect singles statistics');
check(!render('player/p1',pairSample,'en').html.includes('A / B'),'Unresolved pair labels do not create profile history');
pairSample.doubles[0]={...pairSample.doubles[0],player1_id:'p1',partner1_id:'p3',player2_id:'p2',partner2_id:'p4',identity_status:'resolved_members'};
check(render('player/p1',pairSample,'en').html.includes('A / B'),'Resolved doubles appear in member history');
const phasesSample=structuredClone(sample);phasesSample.matches[0].phase='groups';
const phaseView=render('event/ttscore-777',phasesSample,'en');
check(phaseView.html.includes('id="tab-players"')&&phaseView.html.includes('Γιώργος Παίκτης'),'Event opens on the per-player summary');
phaseView.click('tab-matches');
check(phaseView.html.includes('3–1'),'Group result visible before filtering');
check(/class="mr-line win">.*?class="mr-sets">3<.*?class="mr-line ">.*?class="mr-sets">1</.test(phaseView.html),'Match rows list the winner first with the games each player won');
check(phaseView.html.includes('<b>11</b><span>5</span><b>11</b><b>11</b>')&&phaseView.html.includes('<span>5</span><b>11</b><span>8</span><span>7</span>'),'Each game has its own column and the player who won it is emphasised');
phaseView.change('phase-filter','knockout');
check(!phaseView.html.includes('3–1'),'Phase filter excludes group matches');


const longHistory=structuredClone(sample);
longHistory.matches=Array.from({length:51},(_,i)=>({...sample.matches[0],id:'history-'+i,source_url:'https://app.ttscore.io/history-'+i}));
const historyPage=render('player/p1',longHistory,'en');
check(historyPage.html.includes('history-49')&&!historyPage.html.includes('history-50'),'Long player histories paginate');
check(historyPage.html.includes('<strong>51</strong>'),'Player totals include all pages');
historyPage.click('page-next');check(historyPage.html.includes('history-50')&&!historyPage.html.includes('history-49'),'Older player results remain accessible');
const coverageSample=structuredClone(sample);
coverageSample.events.push({id:'ttscore-9999',name:'Deferred Competition',season:'2026-27',source_url:'https://app.ttscore.io/customer/24/event/9999'});
coverageSample.meta.provenance={coverage:{event_catalog:{count:coverageSample.events.length,seasons:['2025-26','2026-27']},events:{777:{singles:1,doubles:0,issues:2,phases:['league']}},leagues:{},rankings:[],batch:{attempted:1,eligible:2,pending:1,as_of:'2026-11-20',deferred:[{event:'9999',reason:'not_finished_by_cutoff'}]}}};
const coveragePage=render('about',coverageSample,'en');
check(coveragePage.html.includes('1/2 additional competitions checked'),'Batch progress is explicit');
check(coveragePage.html.includes('Not finished by the reference date'),'Deferred competitions are distinguished from imported events');
check(coveragePage.html.includes('does not establish complete history'),'Traversal is not labelled historical completeness');
{
// The coverage list on About shows one season at a time, opening on the newest, like the Competitions list.
const aboutSeasons=render('about',coverageSample,'en'),list=html=>html.split('id="season-filter"')[1]||'';
check(list(aboutSeasons.html).startsWith(' class="control"><option value="2026-27" selected>2026-27</option>')&&!aboutSeasons.html.includes('All seasons')&&list(aboutSeasons.html).includes('Deferred Competition')&&!list(aboutSeasons.html).includes('Α1 ΑΝΔΡΩΝ 2025-26'),'The About coverage list opens on the newest season with no all-seasons choice');
aboutSeasons.change('season-filter','2025-26');
check(list(aboutSeasons.html).includes('<option value="2025-26" selected>')&&!list(aboutSeasons.html).includes('Deferred Competition'),'An older season is one choice away on About too');
}
check(['Privacy and personal data','GDPR Article 6(1)(f)','parent or guardian','Hellenic Data Protection Authority','Request a correction or removal'].every(v=>coveragePage.html.includes(v)),'About carries the privacy notice with a removal route');
check(['Προσωπικά δεδομένα','γονέας ή κηδεμόνας','Αίτημα διόρθωσης ή αφαίρεσης'].every(v=>render('about',coverageSample).html.includes(v)),'Privacy notice is available in Greek');
check(['home','events','players','clubs','rankings'].every(route=>!render(route,coverageSample).html.includes('class="statusbox"')),'No partial-coverage box on pages that list results');
check(render('home').html.includes('class="statusbox"'),'An archive without results still says so');
check(render('event/ttscore-9999',coverageSample,'en').html.includes('Not finished by the reference date'),'Event page explains deferral');
coverageSample.meta.provenance.coverage.events['777'].scope='available_results';
coverageSample.meta.provenance.coverage.events['777'].snapshot_date='2026-11-20';
check(render('event/ttscore-777',coverageSample,'en').html.includes('Partial results through'),'Ongoing results disclose the dated partial snapshot');
const kinds=structuredClone(sample);
kinds.events=[{id:'ttscore-1',name:'Open A',season:'2025-26'},{id:'ttscore-2',name:'League B',season:'2025-26'},{id:'ttscore-3',name:'Cup C',season:'2025-26'},{id:'ttscore-4',name:'Queued D',season:'2025-26'}];
kinds.matches=[];
kinds.meta={event_match_counts:{'ttscore-1':5,'ttscore-2':3,'ttscore-3':2},provenance:{coverage:{events:{1:{phases:['groups','knockout']},2:{phases:['league']},3:{phases:['knockout']}},leagues:{},team_tournaments:{3:{}}}}};
const kindList=render('events',kinds,'en');
check(kindList.html.includes('Individual tournament')&&kindList.html.includes('Team · league table')&&kindList.html.includes('Team · knockout'),'Tournaments and leagues share one list with type labels');
check(!kindList.html.includes('Queued D'),'Competitions without results are hidden by default');
kindList.handlers.change({target:{id:'results-only',checked:false}});
check(kindList.html.includes('Queued D')&&kindList.html.includes('Not yet checked'),'Unchecked competitions stay visible on request and are not guessed');
check(render('event/ttscore-3',kinds,'en').html.includes('Team · knockout'),'Team cups with knockout views are not labelled individual');
{
 const roundRobin=structuredClone(kinds);
 roundRobin.meta.provenance.coverage.reviewed_individual_leagues={'2':{players:[]}};
 check(render('event/ttscore-2',roundRobin,'en').html.includes('Individual tournament'),'A reviewed individual round robin is not a team league');
 check(render('event/ttscore-2',kinds,'en').html.includes('Team · league table'),'Ordinary leagues retain their type');
}
// Results that took their day from the competition or the category say so on its page.
{
 const days=structuredClone(kinds),note=(basis,lang='en')=>{
  days.meta.provenance.coverage.reviewed_dates={reviewed:'2026-12-29',events:{'2':{basis,days:[{date:'2025-11-08',category:'Men',games:['1','2']},{date:'2025-11-09',category:'Women',games:['3']}]}}};
  return render('event/ttscore-2',days,lang).html;
 };
 check(note('listing').includes('no day beside 3 of the matches; they carry the day it gives for the competition.'),'A day taken from the listing is explained');
 check(note('notice_by_category').includes('gives for the category.')&&note('notice_by_category','el').includes('για την κατηγορία τους.'),'A day taken from an announcement by category is explained');
 check(!note('printed').includes('no day beside')&&!render('event/ttscore-1',days,'en').html.includes('no day beside'),'A day the source prints needs no note, and neither do other competitions');
}
// Competitions that share a name within a season show where each is held beside the name, in place
// of the venue under it. A venue that is missing, or that another of them has too, adds nothing.
{
const twins=structuredClone(sample);
twins.events.push({id:'ttscore-21',name:'Regional Round',season:'2025-26',start_date:'2025-11-01',region:'ΑΤΤΙΚΗ ΛΗΞΗ ΔΗΛΩΣΕΩΝ 4/3'},
 {id:'ttscore-22',name:'Regional Round',season:'2025-26',start_date:'2025-11-01',region:'Β. ΕΛΛΑΔΑ'},
 {id:'ttscore-23',name:'Regional Round',season:'2024-25',start_date:'2024-11-01',region:'ΘΡΑΚΗ'},
 {id:'ttscore-24',name:'Play Off',season:'2025-26',start_date:'2025-11-02',region:'ΣΕΦ'},
 {id:'ttscore-25',name:'Play Off',season:'2025-26',start_date:'2025-11-03',region:'ΣΕΦ'},
 {id:'ttscore-26',name:'Play Off',season:'2025-26',start_date:'2025-11-04',region:''},
 {id:'ttscore-27',name:'Play Off',season:'2025-26',start_date:'2025-11-05',region:'ΧΙΟΣ'});
const view=render('events',twins,'en');
view.handlers.change({target:{id:'results-only',checked:false}});view.change('season-filter','2025-26');
const row=id=>{const at=view.html.indexOf('href="#event/'+id+'"');return at<0?'':view.html.slice(at,view.html.indexOf('</a>',at))};
check(row('ttscore-21').includes('<h3>Regional Round <span class="event-where">· ΑΤΤΙΚΗ</span></h3>')&&!row('ttscore-21').includes('class="ellipsis"')&&row('ttscore-22').includes('<span class="event-where">· Β. ΕΛΛΑΔΑ</span>'),'Two competitions of one name and season show where each is held beside the name, not under it');
check(row('ttscore-27').includes('<span class="event-where">· ΧΙΟΣ</span>')&&['ttscore-24','ttscore-25'].every(id=>row(id).includes('<h3>Play Off</h3>')&&row(id).includes('<span class="ellipsis">ΣΕΦ</span>'))&&row('ttscore-26').includes('<h3>Play Off</h3>')&&!row('ttscore-26').includes('class="ellipsis"'),'A venue shared with another of them, or missing, adds nothing to the name');
const type=value=>view.handlers.input({target:{id:'search-events',value,matches(sel){return sel.includes('#search-events')}}});
type('ΑΤΤΙΚΗ');
check(row('ttscore-21').includes('<span class="event-where">· ΑΤΤΙΚΗ</span>')&&!row('ttscore-22'),'A search that leaves one of them listed does not change how it is named');
type('');view.change('season-filter','2024-25');
check(row('ttscore-23').includes('<h3>Regional Round</h3>')&&row('ttscore-23').includes('<span class="ellipsis">ΘΡΑΚΗ</span>'),'The same name in another season is not a pair');
check(render('event/ttscore-21',twins,'en').html.includes('<h1 class="title-detail">Regional Round</h1>')&&render('event/ttscore-21',twins,'en').html.includes('<span>⌖ ΑΤΤΙΚΗ</span>'),'The competition\'s own page keeps its name and shows the venue as before');
}
// Nothing is counted as zero that the archive simply does not hold: a competition without doubles or
// team fixtures has two tiles, and a type with no competition in the season is not offered.
{
check(render('event/ttscore-1',kinds,'en').html.includes('<div class="results-grid cols-2">')&&!render('event/ttscore-1',kinds,'en').html.includes('<span>Doubles</span><strong>0</strong>'),'No zero doubles tile');
check(render('event/ttscore-777',sample,'en').html.includes('<div class="results-grid">'),'A competition with team fixtures keeps its third tile');
const fresh=render('events',kinds,'en');
check(!fresh.html.includes('data-kind="unchecked"')&&fresh.html.includes('data-kind="individual"'),'A type with nothing to show is not offered');
fresh.handlers.change({target:{id:'results-only',checked:false}});
check(fresh.html.includes('data-kind="unchecked" aria-pressed="false">'),'It returns once it has competitions to show');
fresh.handlers.click({target:{closest(sel){return sel==='[data-kind]'?{getAttribute(){return 'unchecked'}}:null}}});
fresh.handlers.change({target:{id:'results-only',checked:true}});
check(fresh.html.includes('data-kind="unchecked" aria-pressed="true">'),'The chosen type stays offered, so it can be seen and changed');
}
// Scheduled competitions: the source check found them not yet started and they have no results. They are
// listed apart, above the season's list, soonest first, as of that check; the results-only box and the
// type counts do not count them.
{
// The day is the source check's own (6 Dec 2025), so every competition here is still ahead
// unless a check sets another day.
clock='2025-12-06';
const sched=structuredClone(kinds);
sched.events.push({id:'ttscore-7',name:'Future Open',season:'2025-26',start_date:'2025-12-19',end_date:'2025-12-20',region:'Pefki'},
 {id:'ttscore-8',name:'Soon Champs',season:'2025-26',start_date:'2025-12-12',end_date:'2025-12-13'},
 {id:'ttscore-9',name:'Unfinished Finals',season:'2025-26',start_date:'2025-12-01',end_date:'2025-12-20'},
 {id:'ttscore-10',name:'Played Early',season:'2025-26',start_date:'2025-12-13'},
 {id:'ttscore-11',name:'Older Scheduled',season:'2024-25',start_date:'2024-12-12'});
sched.meta.event_match_counts['ttscore-10']=4;
sched.meta.provenance.coverage.batch={as_of:'2025-12-06',deferred:[{event:'7',reason:'not_started_by_cutoff'},{event:'8',reason:'not_started_by_cutoff'},
 {event:'9',reason:'not_finished_by_cutoff'},{event:'10',reason:'not_started_by_cutoff'},{event:'11',reason:'not_started_by_cutoff'}]};
const list=render('events',sched,'en'),planned=html=>{const head=html.split('Competition list')[0],at=head.indexOf('class="list-head"');return at<0?'':head.slice(at)},main=html=>html.split('Competition list')[1]||'';
check(planned(list.html).includes('>Scheduled</span>')&&planned(list.html).indexOf('Soon Champs')>0&&planned(list.html).indexOf('Soon Champs')<planned(list.html).indexOf('Future Open'),'Scheduled competitions show by default, apart and soonest first');
check(planned(list.html).includes('Not yet started when the source was checked on 6 Dec 2025. Their results are added at a later check.')&&planned(list.html).includes('class="tag is-planned">Scheduled</span>')&&!planned(list.html).includes('Not yet checked'),'They are said to be scheduled as of the source check, not given a guessed type');
check(!list.html.includes('Unfinished Finals')&&!planned(list.html).includes('Played Early')&&main(list.html).includes('Played Early')&&!main(list.html).includes('Future Open'),'Only not-started competitions without results are scheduled, and none is listed twice');
check(!list.html.includes('Older Scheduled'),'Scheduled competitions follow the chosen season');
check(list.html.includes('Not yet checked</button>')===false&&list.html.includes('Not yet checked · 1</button>'),'The type counts leave scheduled competitions out');
list.handlers.change({target:{id:'results-only',checked:false}});
check(main(list.html).includes('Unfinished Finals')&&!main(list.html).includes('Soon Champs')&&planned(list.html).includes('Soon Champs')&&list.html.includes('Not yet checked · 3</button>'),'Unticking results-only adds the others, not the scheduled ones a second time');
list.handlers.input({target:{id:'search-events',value:'pefki',matches(){return true}}});
check(planned(list.html).includes('Future Open')&&!planned(list.html).includes('Soon Champs'),'Search reaches scheduled competitions');
list.handlers.input({target:{id:'search-events',value:'',matches(){return true}}});
list.handlers.click({target:{closest(sel){return sel==='[data-kind]'?{getAttribute(){return 'individual'}}:null}}});
check(!list.html.includes('Soon Champs')&&list.html.includes('Open A'),'A type filter hides scheduled competitions, whose type is not known yet');
check(render('events',sched).html.includes('Προγραμματισμένες')&&render('events',sched).html.includes('Δεν είχαν ξεκινήσει όταν ελέγχθηκε η πηγή, στις 6 Δεκ 2025'),'Scheduled competitions in Greek');
const page=render('event/ttscore-8',sched,'en').html;
check(page.includes('Scheduled · 2025-26')&&page.includes('class="tag is-planned">Scheduled</span>')&&page.includes('Not started by the reference date (6 Dec 2025)'),'The event page says it is scheduled and dates the check');
check(render('event/ttscore-10',sched,'en').html.includes('Not yet checked · 2025-26'),'A not-started competition that has results is not called scheduled');
check(render('event/ttscore-9',sched,'en').html.includes('Not finished by the reference date.'),'Other deferrals keep their wording, undated');
// Home: the four soonest scheduled competitions, above the latest ones, with a link to all of them.
const home=render('home',sched,'en').html,panel=(home.split('Latest competitions')[0].split('Scheduled competitions</h3>')[1]||'');
check(panel.includes('All scheduled · 3 →')&&panel.indexOf('Older Scheduled')>0&&panel.indexOf('Older Scheduled')<panel.indexOf('Soon Champs')&&panel.indexOf('Soon Champs')<panel.indexOf('Future Open'),'The home page lists scheduled competitions soonest first, above the latest ones');
check(panel.includes('Not yet started when the source was checked on 6 Dec 2025.')&&!panel.includes('Played Early')&&!panel.includes('Unfinished Finals'),'The home panel is dated by the check and holds only scheduled competitions');
const many=structuredClone(sched);
for(const [n,day] of [[12,'2025-12-27'],[13,'2026-01-10'],[14,'2026-01-17']]){many.events.push({id:'ttscore-'+n,name:'Later '+n,season:'2025-26',start_date:day});many.meta.provenance.coverage.batch.deferred.push({event:String(n),reason:'not_started_by_cutoff'});}
const manyPanel=(render('home',many,'en').html.split('Latest competitions')[0].split('Scheduled competitions</h3>')[1]||'');
check(manyPanel.includes('All scheduled · 6 →')&&(manyPanel.match(/class="event-row"/g)||[]).length===4&&manyPanel.includes('Later 12')&&!manyPanel.includes('Later 13'),'The home panel shows four and counts the rest');
check(render('home',sched).html.includes('Προγραμματισμένες διοργανώσεις')&&!render('home',kinds,'en').html.includes('Scheduled competitions'),'The home panel is in Greek too, and absent when nothing is scheduled');
// The source's venue field often carries the registration deadline too: lists show the venue alone, a
// scheduled competition's page shows the note apart, and search still reads the whole field.
const venues=structuredClone(sched);
venues.events.find(e=>e.id==='ttscore-7').region='Κλειστό «Κ. Πετρόπουλος» (Πατρών 85)- ΔΗΛΩΣΕΙΣ ΣΥΜΜΕΤΟΧΗΣ Από Δευτέρα 9/11 έως Πέμπτη 19/11 ώρα 23.59';
venues.events.find(e=>e.id==='ttscore-10').region='Σ.Ε.Φ. ΛΗΞΗ ΔΗΛΩΣΕΩΝ 9/11/2022';
venues.events.find(e=>e.id==='ttscore-8').region='ΣΥΜΠΛΗΡΩΜΑΤΙΚΕΣ ΔΗΛΩΣΕΙΣ ΕΩΣ 4/12 ώρα 16.00';
const listed=render('events',venues,'en').html;
check(listed.includes('<span class="ellipsis">Κλειστό «Κ. Πετρόπουλος» (Πατρών 85)</span>')&&listed.includes('<span class="ellipsis">Σ.Ε.Φ.</span>')&&!/ΔΗΛΩΣ/.test(listed),'Lists show the venue without the registration note');
check(render('event/ttscore-7',venues,'en').html.includes('<span>⌖ Κλειστό «Κ. Πετρόπουλος» (Πατρών 85)</span><span>ΔΗΛΩΣΕΙΣ ΣΥΜΜΕΤΟΧΗΣ Από Δευτέρα 9/11 έως Πέμπτη 19/11 ώρα 23.59</span>'),'A scheduled competition shows its registration note apart');
check(!render('event/ttscore-7',venues,'en').html.includes('class="results-grid')&&render('event/ttscore-10',venues,'en').html.includes('class="results-grid'),'A competition that has not started shows no tiles of zeros');
// A scheduled competition of which the archive holds nothing has no tabs, filter or count of zero
// either: only the note that nothing is imported. One row of any kind brings the tabs back.
for(const lang of ['en','el']){
const bare=render('event/ttscore-7',venues,lang).html;
check(!bare.includes('class="subtabs"')&&!bare.includes('tabcount')&&!bare.includes('phase-filter')&&!bare.includes(lang==='en'?'>0 matches<':'>0 αγώνες<'),`A scheduled competition with nothing held shows no tabs, filter or count (${lang})`);
check(bare.includes('<div class="empty">')&&bare.includes(lang==='en'?'Not started by the reference date (6 Dec 2025)':'Δεν είχε ξεκινήσει στην ημερομηνία αναφοράς (6 Δεκ 2025)'),`It keeps the note that nothing is imported and why (${lang})`);
// The label follows the competition's own dates: scheduled before its first day, scheduled for today
// from its first day to its last, results awaited after that. Where it is listed does not change.
{
const label=(day,id='ttscore-8',lang='en')=>{clock=day;const html=render('event/'+id,sched,lang).html;clock='2025-12-06';return (html.match(/<span class="tag is-planned">([^<]*)<\/span>/)||[])[1]};
check(label('2025-12-11')==='Scheduled'&&label('2025-12-12')==='Scheduled for today'&&label('2025-12-13')==='Scheduled for today'&&label('2025-12-14')==='Results awaited','A scheduled competition is said to be scheduled, on today, or awaiting results, by its own dates');
check(label('2025-12-11T21:59:00Z')==='Scheduled'&&label('2025-12-11T22:01:00Z')==='Scheduled for today','The day is the one in Greece, where midnight comes at 22:00 UTC in winter');
check(label('2024-12-11','ttscore-11')==='Scheduled'&&label('2024-12-12','ttscore-11')==='Scheduled for today'&&label('2024-12-13','ttscore-11')==='Results awaited','A one-day competition is on today for that day only');
check(label('2025-12-12','ttscore-8','el')==='Προγραμματισμένη για σήμερα'&&label('2025-12-20','ttscore-8','el')==='Αναμένονται αποτελέσματα'&&label('2025-12-01','ttscore-8','el')==='Προγραμματισμένη','The label is in Greek too');
clock='2025-12-14';
const later=render('events',sched,'en').html,page=render('event/ttscore-8',sched,'en').html;
check(planned(later).includes('Soon Champs')&&planned(later).includes('>Results awaited</span>')&&planned(later).includes('>Scheduled</span>')&&planned(later).includes('No results yet')&&!main(later).includes('Soon Champs'),'After its dates a competition stays in the scheduled list, said to await results');
check(page.includes('<span class="kicker">Results awaited · 2025-26</span>')&&page.includes('<div class="empty">')&&!page.includes('class="subtabs"')&&!page.includes('class="results-grid'),'Its page says the same and still shows no tabs or tiles');
const undated=structuredClone(sched);delete undated.events.find(e=>e.id==='ttscore-8').start_date;delete undated.events.find(e=>e.id==='ttscore-8').end_date;
check((render('event/ttscore-8',undated,'en').html.match(/<span class="tag is-planned">([^<]*)</)||[])[1]==='Scheduled','A competition without dates stays scheduled');
clock='2025-12-06';
}
clock=everyday;
}
const drawn=structuredClone(venues);drawn.fixtures.push({...sample.fixtures[0],id:'f7',event_id:'ttscore-7'});
check(render('event/ttscore-7',drawn,'en').html.includes('<div class="subtabs" role="tablist">')&&render('event/ttscore-7',drawn,'en').html.includes('id="tab-fixtures"')&&!render('event/ttscore-7',drawn,'en').html.includes('class="results-grid'),'A row that arrives before the start brings the tabs back, still without tiles');
check(render('event/ttscore-10',venues,'en').html.includes('<div class="subtabs" role="tablist">')&&render('event/ttscore-777',sample,'en').html.includes('<div class="subtabs" role="tablist">'),'A competition under way or played keeps its tabs');
check(render('event/ttscore-8',venues,'en').html.includes('<span>⌖ —</span><span>ΣΥΜΠΛΗΡΩΜΑΤΙΚΕΣ ΔΗΛΩΣΕΙΣ ΕΩΣ 4/12 ώρα 16.00</span>'),'A field that is only a registration note leaves no venue');
check(render('event/ttscore-10',venues,'en').html.includes('<span>⌖ Σ.Ε.Φ.</span></div>')&&!/ΔΗΛΩΣ/.test(render('event/ttscore-10',venues,'en').html),'Once under way the note is not shown');
venues.events.find(e=>e.id==='ttscore-10').region='ΚΛΕΙΣΤΟ ΓΥΜΝ Ν ΙΩΝΙΑΣ ΒΟΛΟΥ ΛΗΞΗ ΔΗΛ. 20.11.2025 ΩΡΑ 16.00';
check(render('event/ttscore-10',venues,'en').html.includes('<span>⌖ ΚΛΕΙΣΤΟ ΓΥΜΝ Ν ΙΩΝΙΑΣ ΒΟΛΟΥ</span></div>'),'The abbreviated form of the note is cut too');
venues.events.find(e=>e.id==='ttscore-10').region='ΛΟΙΠΗ ΧΩΡΑ 1ος ΟΜΙΛΟΣ';
check(render('event/ttscore-10',venues,'en').html.includes('<span>⌖ ΛΟΙΠΗ ΧΩΡΑ 1ος ΟΜΙΛΟΣ</span></div>'),'A venue without a registration note is shown whole');
const venueSearch=render('events',venues,'en');venueSearch.handlers.input({target:{id:'search-events',value:'δηλωσεις συμμετοχης',matches(){return true}}});
check(planned(venueSearch.html).includes('Future Open')&&!planned(venueSearch.html).includes('Soon Champs'),'Search still reads the whole field');
}
// The Competitions list shows one season at a time, opening on the newest; the About coverage table keeps all seasons.
{
const twoSeasons=structuredClone(kinds);twoSeasons.events.push({id:'ttscore-6',name:'Older Open',season:'2024-25'});
twoSeasons.meta.event_match_counts['ttscore-6']=4;twoSeasons.meta.provenance.coverage.events[6]={phases:['groups']};
const bySeason=render('events',twoSeasons,'en');
check(bySeason.html.includes('<select class="control" id="season-filter"><option value="2025-26" selected>2025-26</option><option value="2024-25" >2024-25</option></select>')&&!bySeason.html.includes('All seasons'),'Competitions open on the newest season and offer no all-seasons choice');
check(bySeason.html.includes('Open A')&&!bySeason.html.includes('Older Open'),'Only the chosen season is listed');
bySeason.change('season-filter','2024-25');
check(bySeason.html.includes('Older Open')&&!bySeason.html.includes('Open A')&&bySeason.html.includes('<option value="2024-25" selected>'),'An older season is one choice away');
bySeason.change('season-filter','all');
check(bySeason.html.includes('Open A')&&!bySeason.html.includes('Older Open'),'A season that does not exist falls back to the newest');
}
const scoped=structuredClone(sample);scoped.events.push({id:'ttscore-5',name:'Solo Open',season:'2025-26'});
scoped.meta.provenance={coverage:{events:{5:{phases:['groups']},777:{phases:['league']}},leagues:{}}};
scoped.matches.push({...sample.matches[0],id:'m3',event_id:'ttscore-5',winner_id:'p2',score1:1,score2:3});
const profile=render('player/p1',scoped,'en');
check(profile.html.includes('All competitions · 2')&&profile.html.includes('Individual tournaments · 1')&&profile.html.includes('Team competitions · 1'),'Profile splits the same history by type');
profile.click('scope-individual');
check(profile.html.includes('✕ 1–3')&&!profile.html.includes('✓ 3–1'),'Type filter narrows the profile history');
const charted=structuredClone(sample);
charted.rankings.push({id:'r0',player_id:'p1',category:'Men',date:'2025-01-03',rank:31,points:70,source_url:'https://app.ttscore.io/test'});
const chart=render('player/p1',charted,'en');
const points=()=>(chart.html.match(/class="pt"/g)||[]).length;
check(chart.html.includes('Ranking points over time')&&points()===3&&chart.html.includes('3/3 snapshots in range')&&chart.html.includes('id="range-all" class="active"'),'Ranking chart opens on the full official history');
chart.click('range-1y');check(points()===2,'1Y range shows only the last twelve months');
chart.click('range-3m');check(points()===2,'Range is measured back from the latest snapshot');
chart.context.location.hash='#home';chart.handlers.hashchange();chart.context.location.hash='#player/p1';chart.handlers.hashchange();
check(points()===3&&chart.html.includes('id="range-all" class="active"'),'Returning to a profile starts on the full history again');
check(!chart.html.includes('rating'),'Official ranking points are never called a rating');
const unscored=structuredClone(sample);for(const r of unscored.rankings)r.points=null;
check(render('player/p1',unscored,'en').html.includes('Ranking position over time'),'Snapshots without points fall back to ranking position');
const youth=structuredClone(sample);
youth.rankings=[
 {id:'y1',player_id:'p1',category:'Παίδες',date:'2026-01-03',rank:4,points:900,source_url:'https://app.ttscore.io/test'},
 {id:'y2',player_id:'p1',category:'Έφηβοι',date:'2026-02-03',rank:2,points:950,source_url:'https://app.ttscore.io/test'},
 {id:'y3',player_id:'p1',category:'Άνδρες',date:'2026-02-03',rank:120,points:950,source_url:'https://app.ttscore.io/test'}];
const career=render('player/p1',youth,'en').html;
check((career.match(/class="pt"/g)||[]).length===2&&!career.includes('id="chart-category"'),'Age categories share one points line per date');
check(career.includes('<br>#120 · Άνδρες<br>#2 · Έφηβοι')&&career.includes('#120 Άνδρες · #2 Έφηβοι'),'Every category position is shown, senior category first');
youth.rankings[2].points=990;
check(render('player/p1',youth,'en').html.includes('id="chart-category"'),'Diverging points fall back to one category at a time');
const rankSearchData=structuredClone(sample);
rankSearchData.players.push({id:'httf-24084',name:'Third Player'});
rankSearchData.rankings.push({id:'r3',player_id:'p2',category:'Men',date:'2026-02-03',rank:3,points:120,source_url:'https://app.ttscore.io/test'},
 {id:'r4',player_id:'httf-24084',category:'Men',date:'2026-02-03',rank:40,points:50,source_url:'https://app.ttscore.io/test'});
const rankSearch=render('rankings',rankSearchData,'en');
const typeRanking=value=>rankSearch.handlers.input({target:{id:'search-rankings',value,matches(){return true}}});
check(rankSearch.html.includes('id="search-rankings"')&&rankSearch.html.includes('Player Two')&&rankSearch.html.includes('Third Player'),'Rankings page offers an athlete search');
typeRanking('giorgos');
check(rankSearch.html.includes('Γιώργος Παίκτης')&&!rankSearch.html.includes('Player Two')&&rankSearch.html.includes('#15')&&rankSearch.html.includes('1 ranking entries match'),'Rankings search finds an athlete by transliterated name and keeps the real position');
rankSearch.change('ranking-date','2026-01-03');
check(rankSearch.html.includes('#20')&&!rankSearch.html.includes('#15'),'Search follows the athlete to a past snapshot');
rankSearch.change('ranking-date','latest');typeRanking('24084');
check(rankSearch.html.includes('Third Player')&&rankSearch.html.includes('#40')&&!rankSearch.html.includes('Γιώργος Παίκτης'),'Rankings search accepts a registration number');
typeRanking('nobody here');
check(rankSearch.html.includes('There are no records matching this selection.'),'Empty search explains there is no match, not missing data');
// Home: one search across the archive, the top of the latest ranking, and recent competitions.
const home=render('home',rankSearchData,'en');
const typeHome=value=>home.handlers.input({target:{id:'search-home',value,matches(){return true}}});
check(home.html.includes('id="search-home"')&&!home.html.includes('class="searchresults"'),'Home offers a search and lists nothing before typing');
typeHome('giorgos');
check(home.html.includes('class="search-hit" href="#player/p1"')&&!home.html.includes('class="search-hit" href="#player/p2"'),'Home search finds an athlete by transliterated name');
typeHome('24084');
check(home.html.includes('class="search-hit" href="#player/httf-24084"'),'Home search accepts a registration number');
typeHome('test club');
check(home.html.includes('class="search-hit" href="#club/c1"'),'Home search covers clubs');
typeHome('zzzz');
check(!home.html.includes('class="search-hit"')&&home.html.includes('There are no records matching this selection.'),'Home search says when nothing matches');
typeHome('');
const ranksAt=home.html.indexOf('Top of the rankings'),placeOf=id=>home.html.indexOf('class="rank-row" href="#player/'+id+'"',ranksAt);
check(ranksAt>0&&placeOf('p2')>0&&placeOf('p2')<placeOf('p1')&&placeOf('p1')<placeOf('httf-24084'),'Home lists the latest official ranking in position order');
check(!render('home',db,'en').html.includes('Top of the rankings'),'Home has no ranking panel before rankings are imported');
const homeEvents=render('home',kinds,'en').html;
check(homeEvents.includes('Open A')&&!homeEvents.includes('Queued D'),'Home leads with competitions that have results');
const row=(group,slot,points,club,extra={})=>({id:`ttscore-standing-${group}-${slot}`,event_id:'ttscore-777',group_id:group,category:'Men',slot,club_name:club,team_name:club,club_id:'',wins:1,losses:0,disqualified:0,points,as_of:'2026-11-20',source_id:'s',source_url:'https://app.ttscore.io/tournament_groups_league.php?event=777&customer=24',...extra});
const league=structuredClone(sample);
league.standings=[row('55',1,4,'Slot One'),row('55',2,9,'Test Club',{club_id:'c1',disqualified:3}),row('55',3,4,'Slot Three',{team_name:'Slot Three B'}),row('55',4,2,'A.C. Dotted',{team_name:'AC Dott'}),
 row('56',1,0,'Unplayed One',{category:'Women',wins:0}),row('56',2,0,'<b>Unplayed</b>',{category:'Women',wins:0})];
const table=render('event/ttscore-777',league,'en');
const cells=html=>[...html.matchAll(/<tr><td><strong>([^<]*)<\/strong><\/td><td>(?:<a[^>]*>)?([^<]*)/g)].map(m=>m[1]+' '+m[2]);
check(table.html.includes('id="tab-standings"')&&table.html.includes('aria-selected="true">Standings'),'League pages open on the standings tab');
check(JSON.stringify(cells(table.html).slice(0,4))===JSON.stringify(['1 Test Club','2= Slot One','2= Slot Three','4 A.C. Dotted']),'Teams are ordered by the source points and level teams share a position');
check(table.html.includes('href="#club/c1"')&&table.html.includes('<td>3</td><td><strong>9</strong>'),'Standings link known clubs and show the published Disq and points');
check(table.html.includes('<div class="smalltext">Slot Three B</div>')&&!table.html.includes('AC Dott'),'A second team label is shown only when it adds to the club name');
check(JSON.stringify(cells(table.html).slice(4))===JSON.stringify(['— Unplayed One','— &lt;b&gt;Unplayed&lt;/b&gt;'])&&table.html.includes('The source had published no results for this group.'),'A group without published results has no positions');
check(table.html.includes('not calculated from the fixtures in this archive')&&table.html.includes('Retrieved from TTScore: 20 Nov 2026'),'Standings are labelled as the source table with its retrieval date');
table.click('tab-players');check(table.html.includes('Γιώργος Παίκτης')&&!table.html.includes('Slot One'),'The other event tabs stay reachable');
check(render('event/ttscore-777',league,'el').html.includes('>Βαθμολογία <span'),'Greek standings tab label');
check(!render('event/ttscore-777',sample,'en').html.includes('tab-standings'),'Events without a published table have no standings tab');
const chipsOf=html=>[...html.matchAll(/class="form-day[^>]*><span class="smallmuted">([^<]*)</g)].map(m=>m[1]);
const insight=structuredClone(sample);
insight.players.push({id:'p3',name:'Third Opponent'},{id:'p4',name:'<i>Fourth</i>'});
const single=(id,opp,won,mine,theirs,extra={})=>({id,event_id:'ttscore-777',date:'2026-03-01',player1_id:'p1',player2_id:opp,winner_id:won?'p1':opp,score1:mine,score2:theirs,status:'completed',source_url:'https://app.ttscore.io/test',...extra});
insight.matches=[single('a','p2',true,3,0),single('b','p2',true,3,2),single('c','p2',false,2,3),single('d','p3',false,0,3),single('e','p3',true,3,1),
 {...single('f','p4',true,1,3),player1_id:'p4',player2_id:'p1'},single('g','p4',true,4,3,{best_of:7}),single('h','p2',true,3,0,{status:'walkover'})];
insight.match_ranks={format:'match-ranks-v1',dates:['2026-02-01'],categories:['Men'],rows:{a:[0,0,10,4],b:[0,0,10,20],c:[0,0,10,4],d:[0,0,10,10],e:[0,0,null,7],f:[0,0,2,10]}};
const breakdown=render('player/p1',insight,'en').html;
const stat=(label,record)=>breakdown.includes(`${label}</span><span><b>${record}</b>`);
check(JSON.stringify([...breakdown.matchAll(/class="(?:won|lost)">. (\d+–\d+)<\/span><\/span><b>(\d+)<\/b>/g)].map(m=>m[1]+' x'+m[2]))===JSON.stringify(['3–0 x1','3–1 x2','3–2 x1','4–3 x1','2–3 x1','0–3 x1']),'Score lines count completed singles from the profile player\'s side, wins first');
check(stat('Matches that went to the final game','2–1')&&breakdown.includes('Games won–lost</span><b>18–13</b>'),'Final-game record respects each match format; walkovers are left out');
check(stat('Opponent ranked higher','2–1')&&stat('Opponent ranked lower','1–0')&&stat('Opponent in the same position','0–1')&&stat('No comparison','2–0'),'Record is split by the opponent\'s official position on the match day');
check(JSON.stringify([...breakdown.matchAll(/<strong>#(\d+)<\/strong>/g)].map(m=>m[1]))===JSON.stringify(['2','4','7','20']),'Best wins list the highest-placed beaten opponents first');
check(breakdown.includes('&lt;i&gt;Fourth&lt;/i&gt;')&&!breakdown.includes('<i>Fourth'),'Opponent names in the breakdown are HTML escaped');
check(/Most-played opponents<\/h3>.*?Player Two.*?Fourth.*?Third Opponent.*?3 opponents/s.test(breakdown),'Most-played opponents are ordered by matches, then wins');
check(!breakdown.includes('rating'),'The breakdown never calls official positions a rating');
// A competition whose results have no day of their own shows its dates wherever one of them would show a day.
{
 const final=structuredClone(insight),days=(basis,from)=>{(final.meta.provenance??={}).coverage={...final.meta.provenance.coverage,events:{777:{singles:7,issues:0}},reviewed_dates:{events:{777:{basis,dates:[from,'2026-03-03'],days:[{date:'2026-03-03',category:'Men',games:['1']}]}}}};};
 for(const m of final.matches)m.date='2026-03-03';
 final.fixtures=(final.fixtures||[]).map(x=>({...x,event_id:'ttscore-777',date:'2026-03-03'}));
 days('competition_dates','2026-02-27');
 const page=render('player/p1',final,'en').html,event=render('event/ttscore-777',final,'en').html,club=final.fixtures.length?render('club/'+final.fixtures[0].home_club_id,final,'en').html:'';
 for(const [where,html] of [['profile',page],['competition',event],['club',club]])check(!html.replaceAll('27 Feb – 3 Mar 2026','').includes('3 Mar 2026'),`The ${where} page never gives the last day of such a competition as the day of a match`);
 check(chipsOf(page).join()==='27 Feb – 3 Mar 2026'&&page.includes('Best wins')&&page.includes('· 27 Feb – 3 Mar 2026</span>'),'It is one entry in form, and best wins give its dates');
 check(render('player/p1',final,'el').html.includes('27 Φεβ – 3 Μαρ 2026'),'The dates are given in Greek as well');
 check(event.includes('The source does not say on which day each match was played')&&!event.includes('no day beside'),'The competition page says that the days are not known');
 final.walkovers={'ttscore-777':{event_id:'ttscore-777',reason:'group_walkover',statistics:false,results:[{id:'w1',date:'2026-03-03',category:'Men',player1_id:'p1',player2_id:'p2',score1:1,score2:3,games:[[3,11]],source_url:'https://app.ttscore.io/test',matrix_url:'https://app.ttscore.io/test'}]}};
 const history=render('event/ttscore-777',final,'en');history.click('tab-historyTab');
 check(history.html.includes('data-history-id="w1"><h4>27 Feb – 3 Mar 2026 ·'),'A walkover kept as history gives the dates too');
 delete final.walkovers;
 days('competition_dates','2026-03-01');
 check(chipsOf(render('player/p1',final,'en').html).join()==='1–3 Mar 2026','Dates within one month name it once');
 days('listing','2026-03-01');
 check(chipsOf(render('player/p1',final,'en').html).join()==='3 Mar 2026','Any other reviewed day is shown as a day');
}
const unranked=structuredClone(insight);delete unranked.match_ranks;
const plain=render('player/p1',unranked,'en').html;
check(plain.includes('Score lines')&&!plain.includes('Best wins')&&!plain.includes('Opponent ranked higher'),'Ranking panels appear only when positions are known for the player\'s matches');
const noLevel=structuredClone(insight);delete noLevel.match_ranks.rows.d;
check(!render('player/p1',noLevel,'en').html.includes('Opponent in the same position'),'The same-position row is shown only when it happened');
check(!render('player/p1',rankingsOnly,'en').html.includes('Match breakdown'),'Profiles without imported matches show no breakdown');
const scopedBreakdown=render('player/p1',scoped,'en');
check(scopedBreakdown.html.includes('Games won–lost</span><b>4–4</b>'),'Breakdown covers every competition type by default');
scopedBreakdown.click('scope-individual');
check(scopedBreakdown.html.includes('Games won–lost</span><b>1–3</b>'),'Breakdown follows the competition type filter');
check(render('player/p1',insight,'el').html.includes('Ανάλυση αγώνων'),'Greek breakdown heading');
// Form on a profile is counted in whole match days, because the source gives no order within a day.
const formPart=html=>{const at=html.indexOf('<section class="white-panel form-panel">');return at<0?'':html.slice(at,html.indexOf('</section>',at)+10)};
const formed=structuredClone(sample);formed.events.push({id:'ttscore-5',name:'Solo "<b>" Open',season:'2025-26'});
const formMatch=(id,date,winner,event='ttscore-777')=>({...sample.matches[0],id,date,event_id:event,winner_id:winner});
formed.matches.push(formMatch('f0','2026-02-03','p1'),formMatch('f1','2026-01-10','p1','ttscore-5'),formMatch('f2','2026-01-10','p1','ttscore-5'),formMatch('f3','2026-01-17','p1','ttscore-5'),formMatch('f4','2026-01-17','p1'),formMatch('f5','2026-01-24','p2','ttscore-5'),formMatch('f6','2026-01-24','p1','ttscore-5'));
const formEn=formPart(render('player/p1',formed,'en').html);
const chips=part=>[...part.matchAll(/<(a|span) class="form-day( unbeaten)?"[^>]*><span class="smallmuted">([^<]*)<\/span><b>([^<]*)<\/b>/g)].map(m=>`${m[3]} ${m[4]}${m[2]?' unbeaten':''}${m[1]==='a'?' link':''}`);
check(chips(formEn).join('|')==='3 Feb 2026 2–0 unbeaten link|24 Jan 2026 1–1 link|17 Jan 2026 2–0 unbeaten|10 Jan 2026 2–0 unbeaten link','The form strip gives each match day its wins and defeats, newest first, and marks the days without a defeat');
check(formEn.includes('<a class="form-day unbeaten" href="#event/ttscore-777" title="Α1 ΑΝΔΡΩΝ 2025-26">')&&formEn.includes('title="Solo &quot;&lt;b&gt;&quot; Open"')&&formEn.includes('<span class="form-day unbeaten"><span class="smallmuted">17 Jan 2026'),'A match day links to its competition, with the name escaped, and to none when it spans two');
check(!formEn.includes('4 Feb 2026'),'A walkover is no match day, as it is no result in the win rate');
check(formEn.includes('Record over these days</span><span><b>7–1</b> <span class="smallmuted">88%</span>'),'The strip is summed up as one record');
check(formEn.includes('Match days in a row without a defeat, up to the latest match<span class="smallmuted form-span">3 Feb 2026</span></span><span><b>1</b> day · <b>2</b> wins</span>'),'The run standing at the latest match is counted in days and the wins they hold');
check(formEn.includes('Most match days in a row without a defeat in the archive<span class="smallmuted form-span">10 Jan 2026 – 17 Jan 2026</span></span><span><b>2</b> days · <b>4</b> wins</span>'),'The longest run names its days, its wins and its dates');
check(formEn.includes('so form is counted in whole match days')&&!/streak|losing|defeats in a row/i.test(formEn),'The panel says why it counts days, and counts no run of defeats');
const shuffled=structuredClone(formed);shuffled.matches.reverse();
check(formPart(render('player/p1',shuffled,'en').html)===formEn,'The order of the matches within a day, or in the data, changes nothing in the panel');
const mixedDay=structuredClone(formed);mixedDay.matches.push(formMatch('f7','2026-02-03','p2'),formMatch('f8','2026-02-03','p1'),formMatch('f9','2026-02-03','p1'));
const mixedPart=formPart(render('player/p1',mixedDay,'en').html);
check(chips(mixedPart)[0]==='3 Feb 2026 4–1 link'&&!mixedPart.includes('up to the latest match')&&mixedPart.includes('<b>2</b> days · <b>4</b> wins'),'A day with a defeat ends the run whatever else was won on it, and no standing run is a row left out');
const unbroken=structuredClone(formed);unbroken.matches=unbroken.matches.filter(m=>m.id!=='f5');
const unbrokenPart=formPart(render('player/p1',unbroken,'en').html);
check(unbrokenPart.includes('Most match days in a row without a defeat in the archive, up to the latest match<span class="smallmuted form-span">10 Jan 2026 – 3 Feb 2026</span></span><span><b>4</b> days · <b>7</b> wins</span>')&&unbrokenPart.split('class="stat-row"').length===3,'A longest run that still stands is one row, not two');
const beaten=formPart(render('player/p2',formed,'en').html);
check(chips(beaten).join('|')==='3 Feb 2026 0–2 link|24 Jan 2026 1–1 link|17 Jan 2026 0–2|10 Jan 2026 0–2 link'&&beaten.includes('<b>1–7</b>')&&!beaten.includes('in a row')&&!beaten.includes('<b>0</b>'),'An athlete with no day without a defeat gets no run row and no zero');
const manyDays=structuredClone(sample);manyDays.matches=Array.from({length:12},(_,i)=>formMatch('d'+i,`2026-03-${String(i+1).padStart(2,'0')}`,i<2?'p2':'p1'));
const manyPart=formPart(render('player/p1',manyDays,'en').html);
check(chips(manyPart).length===10&&chips(manyPart)[0].startsWith('12 Mar 2026')&&chips(manyPart)[9].startsWith('3 Mar 2026')&&manyPart.includes('<b>10–0</b> <span class="smallmuted">100%</span>')&&manyPart.includes('3 Mar 2026 – 12 Mar 2026</span></span><span><b>10</b> days · <b>10</b> wins'),'The strip holds the ten most recent match days and its record covers only those');
const undated=structuredClone(formed);undated.matches.push({...formMatch('f10','','p2')},{...formMatch('f11','soon','p2')});
check(formPart(render('player/p1',undated,'en').html)===formEn,'A result without a usable date cannot be placed on a day and is left out');
const formScoped=structuredClone(formed);formScoped.meta.provenance={coverage:{events:{5:{phases:['groups']},777:{phases:['league']}},leagues:{}}};
const formScope=render('player/p1',formScoped,'en');formScope.click('scope-team');
check(chips(formPart(formScope.html)).join('|')==='3 Feb 2026 2–0 unbeaten link|17 Jan 2026 1–0 unbeaten link'&&formPart(formScope.html).includes('<b>2</b> days · <b>3</b> wins'),'Form follows the competition type filter');
const runsData=structuredClone(sample);const marchDay=(day,winner,n=1)=>Array.from({length:n},(_,i)=>formMatch(`r${day}-${i}`,`2026-03-${String(day).padStart(2,'0')}`,winner));
runsData.matches=[...marchDay(1,'p1',5),...marchDay(2,'p2'),...[3,4,5].flatMap(d=>marchDay(d,'p1')),...marchDay(6,'p2'),...[7,8,9].flatMap(d=>marchDay(d,'p1')),...marchDay(10,'p2')];
check(formPart(render('player/p1',runsData,'en').html).includes('in the archive<span class="smallmuted form-span">7 Mar 2026 – 9 Mar 2026</span></span><span><b>3</b> days · <b>3</b> wins</span>'),'The longest run is the one of most days, not of most wins, and of two alike the more recent');
runsData.matches.push(formMatch('r4-extra','2026-03-04','p1'));
check(formPart(render('player/p1',runsData,'en').html).includes('in the archive<span class="smallmuted form-span">3 Mar 2026 – 5 Mar 2026</span></span><span><b>3</b> days · <b>4</b> wins</span>'),'Of two runs of as many days, the one holding more wins is the longest');
const loneWin=formPart(render('player/p1',sample,'en').html);
check(chips(loneWin).join('|')==='3 Feb 2026 1–0 unbeaten link'&&loneWin.includes('<b>1–0</b> <span class="smallmuted">100%</span>')&&!loneWin.includes('in a row'),'One win alone is a match day but no run');
const formEl=formPart(render('player/p1',formed,'el').html);
check(formEl.includes('<h3>Φόρμα</h3>')&&formEl.includes('<b>1</b> ημέρα · <b>2</b> νίκες')&&formEl.includes('<b>2</b> ημέρες · <b>4</b> νίκες')&&formEl.includes('Σύνολο σε αυτές τις ημέρες')&&formEl.includes('η φόρμα μετρά ολόκληρες αγωνιστικές ημέρες'),'Greek form panel');
check(formPart(render('player/p1',rankingsOnly,'en').html)===''&&render('player/p1',formed,'en').html.indexOf('form-panel')<render('player/p1',formed,'en').html.indexOf('Score lines'),'Form opens the match breakdown, and a profile without results has none');
// Following athletes and clubs: a list kept in the browser's own store and nowhere else.
// One store stands for one browser: the pages opened on it share it, as tabs do.
const browserStore=(lang='en',held={})=>({held,getItem:key=>key==='tt_lang'?lang:Object.prototype.hasOwnProperty.call(held,key)?held[key]:null,setItem(key,value){held[key]=String(value)}});
const openIn=(store,route,data)=>render(route,data,store.getItem('tt_lang'),undefined,{localStorage:store});
const star=(page,value)=>page.handlers.click({target:{closest:sel=>sel==='[data-follow]'?{getAttribute:()=>value}:null}});
const followPart=html=>{const at=html.indexOf('<section class="digest following"');return at<0?'':html.slice(at).split(/<section class="digest" aria-labelledby="digest-title">|<div class="home-grid/)[0]};
const followLinks=part=>[...part.matchAll(/<a class="listname" href="#(?:player|club)\/([^"]*)">/g)].map(m=>m[1]).join();
const followed=structuredClone(sample);
followed.players.push({id:'p3',name:'Third "<i>" Player',club_id:''});
followed.rankings[0].previous_rank=20;
followed.meta={...followed.meta,latest:{players:{p1:['2026-02-03',1,0,'ttscore-777'],p2:['2026-02-02',0,1,'']},clubs:{c1:['2026-02-03',1,0,0,'ttscore-777'],c2:['2026-02-01',0,1,2,'']}}};
const nobody=browserStore();
check(openIn(nobody,'home',followed).html===render('home',followed,'en').html&&!openIn(nobody,'home',followed).html.includes('following'),'With no one followed the home page is as it was');
const profileTab=openIn(nobody,'player/p1',followed);
check(profileTab.html.includes('<button type="button" class="ghost-btn small follow-btn" data-follow="player:p1" aria-pressed="false" title="Those you follow appear on the home page. The list is kept in this browser only."><span aria-hidden="true">☆</span> Follow</button>')&&openIn(nobody,'club/c1',followed).html.includes('data-follow="club:c1" aria-pressed="false"'),'Athlete and club pages offer a star to follow them');
star(profileTab,'player:p1');
check(nobody.held.tt_follow==='{"players":["p1"],"clubs":[]}'&&profileTab.html.includes('data-follow="player:p1" aria-pressed="true"')&&profileTab.html.includes('<span aria-hidden="true">★</span> Following</button>'),'The star follows the athlete and the browser keeps the list');
const stripEn=followPart(openIn(nobody,'home',followed).html);
check(stripEn.includes('<h3 id="following-title">Following</h3>')&&stripEn.includes('<h3>Players · 1</h3>')&&!stripEn.includes('<h3>Clubs'),'The home page gains a strip of those followed, with only the kinds that are');
check(stripEn.includes('<a class="listname" href="#player/p1">Γιώργος Παίκτης</a><div class="listmeta">Test Club · <b>#15</b> Men <span class="move up" title="Up 5 places since the previous list (#20)">')&&stripEn.includes(' · 3 Feb 2026 · <a class="digest-event" href="#event/ttscore-777">Α1 ΑΝΔΡΩΝ 2025-26</a></div></div><div class="digest-value"><b>1–0</b><button type="button" class="follow-star" data-follow="player:p1" aria-label="Stop following Γιώργος Παίκτης" title="Stop following">★</button>'),'A followed athlete shows the club, the ranking position and its move, and the latest match day with its competition and its wins–defeats');
check(openIn(nobody,'home',followed).html.indexOf('class="digest following"')<openIn(nobody,'home',followed).html.indexOf('Latest competitions')&&stripEn.includes('The list is kept in this browser only and is sent nowhere.'),'The strip opens the home page and says where the list is kept');
star(profileTab,'player:p1');
check(nobody.held.tt_follow==='{"players":[],"clubs":[]}'&&profileTab.html.includes('aria-pressed="false"')&&followPart(openIn(nobody,'home',followed).html)==='','The star pressed again stops following');
// Two tabs opened before either star is pressed: the second must not overwrite the first.
const tabs=browserStore(),tabOne=openIn(tabs,'player/p1',followed),tabTwo=openIn(tabs,'player/p2',followed);
star(tabOne,'player:p1');star(tabTwo,'player:p2');
check(tabs.held.tt_follow==='{"players":["p1","p2"],"clubs":[]}','Stars pressed in two open tabs add up');
star(tabOne,'player:p1');
check(tabs.held.tt_follow==='{"players":["p2"],"clubs":[]}','A tab that stops following one athlete leaves the other tab\'s athlete followed');
const mixedStore=browserStore('en',{tt_follow:'{"players":["p3","p2","p1"],"clubs":["c2","c1"]}'}),mixedTab=openIn(mixedStore,'home',followed),mixedStrip=followPart(mixedTab.html);
check(followLinks(mixedStrip)==='p1,p2,p3,c1,c2','Those followed are listed by their latest day, newest first, and those without results last');
check(mixedStrip.includes('<a class="listname" href="#player/p3">Third &quot;&lt;i&gt;&quot; Player</a><div class="listmeta">No results in the archive</div></div><div class="digest-value"><button')&&mixedStrip.includes('aria-label="Stop following Third &quot;&lt;i&gt;&quot; Player"'),'An athlete without results, club or ranking is listed by name alone, escaped');
check(mixedStrip.includes('<a class="listname" href="#player/p2">Player Two</a><div class="listmeta">Other Club · 2 Feb 2026</div></div><div class="digest-value"><b>0–1</b>'),'A day that spans two competitions names none');
check(mixedStrip.includes('<h3>Clubs · 2</h3>')&&mixedStrip.includes('<a class="listname" href="#club/c1">Test Club</a><div class="listmeta">3 Feb 2026 · <a class="digest-event" href="#event/ttscore-777">Α1 ΑΝΔΡΩΝ 2025-26</a></div></div><div class="digest-value"><b>1–0</b><button type="button" class="follow-star" data-follow="club:c1" aria-label="Stop following Test Club"')&&mixedStrip.includes('<a class="listname" href="#club/c2">Other Club</a><div class="listmeta">1 Feb 2026 · 2 drawn</div></div><div class="digest-value"><b>0–1</b>'),'A followed club shows its latest fixture day as won–lost, with any draws named');
star(mixedTab,'player:p2');
check(mixedStore.held.tt_follow==='{"players":["p3","p1"],"clubs":["c2","c1"]}'&&followLinks(followPart(mixedTab.html))==='p1,p3,c1,c2','The star on a row of the strip stops following from there');
for(const raw of ['el','','null','[]','7','{"players":"p1"}','{"players":[1,null,{"a":1},["p1"]],"clubs":7}','{"clubs":["c1"]']){
 const odd=browserStore('en',{tt_follow:raw});
 check(followPart(openIn(odd,'home',followed).html)===''&&openIn(odd,'player/p1',followed).html.includes('aria-pressed="false"'),'A stored value that is no list means no one is followed: '+raw);
}
const doubled=browserStore('en',{tt_follow:'{"players":["p1","p1","",null,"p1"],"extra":true}'});
check(followLinks(followPart(openIn(doubled,'home',followed).html))==='p1','An id stored twice is one row');
const mergedData=structuredClone(followed);mergedData.meta.identity_corrections={players:{'httf-old':'p1'},clubs:{'club-old':'c1'}};
const stale=browserStore('en',{tt_follow:'{"players":["httf-old","httf-unknown","<img src=x>"],"clubs":["club-old","club-unknown"]}'}),staleHome=openIn(stale,'home',mergedData).html;
check(followLinks(followPart(staleHome))==='p1,c1'&&!staleHome.includes('httf-unknown')&&!staleHome.includes('<img src=x>')&&!staleHome.includes('club-unknown'),'An id merged away since is read as the profile it became, and an unknown id shows nothing');
const staleProfile=openIn(stale,'player/p1',mergedData);
check(staleProfile.html.includes('data-follow="player:p1" aria-pressed="true"'),'The kept profile knows it is followed under its old id');
star(staleProfile,'player:p2');
check(stale.held.tt_follow==='{"players":["httf-old","httf-unknown","<img src=x>","p2"],"clubs":["club-old","club-unknown"]}','Following someone else leaves ids the archive does not know where they were');
star(staleProfile,'player:p1');star(staleProfile,'player:httf-unknown');star(staleProfile,'team:p1');star(staleProfile,'p1');
check(stale.held.tt_follow==='{"players":["httf-unknown","<img src=x>","p2"],"clubs":["club-old","club-unknown"]}','Stopping removes the old id too, and a star for nobody known changes nothing');
// A browser that refuses storage: the list holds for the visit and the page does not fail.
const navigate=(page,route)=>{page.context.location.hash='#'+route;page.handlers.hashchange();return page};
for(const [what,store] of [['reading and writing',{getItem(key){if(key==='tt_lang')return 'en';throw new Error('denied')},setItem(){throw new Error('denied')}}],['writing',{getItem:key=>key==='tt_lang'?'en':null,setItem(){throw new Error('full')}}]]){
 const refused=render('player/p1',followed,'en',undefined,{localStorage:store});
 star(refused,'player:p1');
 check(refused.html.includes('data-follow="player:p1" aria-pressed="true"')&&followLinks(followPart(navigate(refused,'home').html))==='p1','A browser that refuses '+what+' the list still follows for the visit');
 star(refused,'player:p1');
 check(followPart(refused.html)==='','And stops following for the visit');
}
const crowd=structuredClone(followed);crowd.meta.latest.players={};
for(let i=1;i<=8;i++){crowd.players.push({id:'q'+i,name:'Athlete '+i,club_id:'c1'});crowd.meta.latest.players['q'+i]=[`2026-01-0${i}`,i,0,''];}
const crowdStore=browserStore('en',{tt_follow:JSON.stringify({players:crowd.players.filter(p=>p.id[0]==='q').map(p=>p.id),clubs:[]})}),crowdHome=openIn(crowdStore,'home',crowd);
check(followLinks(followPart(crowdHome.html))==='q8,q7,q6,q5,q4,q3'&&followPart(crowdHome.html).includes('<h3>Players · 8</h3>')&&followPart(crowdHome.html).includes('id="follow-all-players" aria-expanded="false">Show all · 8</button>'),'A long list shows its six newest and says how many there are');
crowdHome.click('follow-all-players');
check(followLinks(followPart(crowdHome.html))==='q8,q7,q6,q5,q4,q3,q2,q1'&&followPart(crowdHome.html).includes('aria-expanded="true">Show fewer</button>'),'The whole list opens on request');
crowdHome.click('follow-all-players');
check(followLinks(followPart(crowdHome.html))==='q8,q7,q6,q5,q4,q3','And closes again');
const greekStore=browserStore('el',{tt_follow:'{"players":["p1","p3"],"clubs":["c2"]}'}),stripEl=followPart(openIn(greekStore,'home',followed).html);
check(stripEl.includes('<h3 id="following-title">Ακολουθείτε</h3>')&&stripEl.includes('<h3>Αθλητές · 2</h3>')&&stripEl.includes('<h3>Σωματεία · 1</h3>')&&stripEl.includes('aria-label="Διακοπή παρακολούθησης: Γιώργος Παίκτης"')&&stripEl.includes('Χωρίς αποτελέσματα στο αρχείο')&&stripEl.includes('2 ισοπαλίες')&&stripEl.includes('δεν αποστέλλεται πουθενά')&&openIn(greekStore,'player/p2',followed).html.includes('<span aria-hidden="true">☆</span> Ακολούθηση</button>')&&openIn(greekStore,'player/p1',followed).html.includes('<span aria-hidden="true">★</span> Ακολουθείτε</button>'),'Greek follow labels');
check(render('about',followed,'en').html.includes('it stores only your language choice, your choice of light or dark appearance if you make one, and the athletes and clubs you choose to follow in your browser. That list stays there: it is sent nowhere, and the site requests nothing because of it.')&&render('about',followed,'el').html.includes('αποθηκεύει στον browser σας μόνο την επιλογή γλώσσας, την επιλογή φωτεινής ή σκοτεινής εμφάνισης, αν κάνετε μία, και τους αθλητές και τα σωματεία που επιλέγετε να ακολουθείτε. Η λίστα αυτή μένει εκεί: δεν αποστέλλεται πουθενά'),'The privacy notice says what the browser keeps and that the list is sent nowhere');
// The built page's own summary, whatever this week's data are: every row it holds has the shape the
// strip reads, and the strip renders it as the summary says. These checks run in the unattended
// weekly refresh, so they ask no more of the data than the page does: an id the page does not know
// is passed over there, and is no failure here.
const builtLatest=built.meta.latest,isoDay=/^\d{4}-\d{2}-\d{2}$/,count=v=>Number.isInteger(v)&&v>=0;
check(builtLatest&&Object.keys(builtLatest.players).length>0&&Object.keys(builtLatest.clubs).length>0,'The built page carries the latest day of its athletes and clubs');
const builtIds={players:new Set(built.players.map(p=>p.id)),clubs:new Set(built.clubs.map(c=>c.id))};
check(Object.values(builtLatest.players).every(r=>Array.isArray(r)&&r.length===4&&isoDay.test(r[0])&&count(r[1])&&count(r[2])&&r[1]+r[2]>0&&typeof r[3]==='string'),'Every athlete row of the built summary is a day, its wins and defeats, and a competition or none');
check(Object.values(builtLatest.clubs).every(r=>Array.isArray(r)&&r.length===5&&isoDay.test(r[0])&&count(r[1])&&count(r[2])&&count(r[3])&&r[1]+r[2]+r[3]>0&&typeof r[4]==='string'),'Every club row of the built summary is a day, its fixtures won, lost and drawn, and a competition or none');
const pickedPlayers=Object.keys(builtLatest.players).filter(id=>builtIds.players.has(id)).slice(0,3),pickedClubs=Object.keys(builtLatest.clubs).filter(id=>builtIds.clubs.has(id)).slice(0,2);
const builtStrip=followPart(openIn(browserStore('en',{tt_follow:JSON.stringify({players:pickedPlayers,clubs:pickedClubs})}),'home',built).html);
const builtDay=day=>new Intl.DateTimeFormat('en-GB',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}).format(new Date(day+'T12:00:00Z'));
const builtRow=(kind,id,r)=>{const at=builtStrip.indexOf(`<a class="listname" href="#${kind}/${encodeURIComponent(id)}">`),row=at<0?'':builtStrip.slice(at,builtStrip.indexOf('</button>',at));return row.includes(builtDay(r[0]))&&row.includes(`<b>${r[1]}–${r[2]}</b>`)};
check(pickedPlayers.length>0&&pickedPlayers.every(id=>builtRow('player',id,builtLatest.players[id]))&&pickedClubs.every(id=>builtRow('club',id,builtLatest.clubs[id])),'The strip renders the built page\'s own rows: the day and the wins–defeats the build counted');
{
 // Where the keyboard is after a star is pressed. The page stub gains what a browser offers: the
 // stars now on the page, in order, and the first heading of the main content.
 const watch=page=>{const log=[];
  page.context.document.querySelectorAll=sel=>sel==='[data-follow]'?[...page.html.matchAll(/data-follow="([^"]*)"/g)].map(m=>({getAttribute:()=>m[1],focus(){log.push(m[1])}})):[];
  page.context.document.querySelector=sel=>sel==='main h2,main h3'&&/<main[^>]*>[\s\S]*?<h3/.test(page.html)?{setAttribute(name,value){log.push(name+'='+value)},focus(){log.push('heading')}}:null;
  return log};
 const five='{"players":["p3","p2","p1"],"clubs":["c2","c1"]}';   // drawn as p1, p2, p3, c1, c2
 const stop=(stored,value,data=followed)=>{const store=browserStore('en',{tt_follow:stored}),page=openIn(store,'home',data),log=watch(page);star(page,value);return {log,left:followLinks(followPart(page.html)),page}};
 let pressed=stop(five,'player:p2');
 check(pressed.left==='p1,p3,c1,c2'&&pressed.log.join()==='player:p3','Stopping from a row of the strip moves the keyboard to the row that took its place');
 pressed=stop(five,'player:p3');
 check(pressed.left==='p1,p2,c1,c2'&&pressed.log.join()==='club:c1','After the last athlete row the keyboard goes on to the first club');
 pressed=stop(five,'club:c2');
 check(pressed.left==='p1,p2,p3,c1'&&pressed.log.join()==='club:c1','After the last row of the strip the keyboard goes to the row before it');
 pressed=stop('{"players":["p1"],"clubs":[]}','player:p1');
 check(pressed.left===''&&pressed.log.join()==='tabindex=-1,heading','When the last one is stopped and the strip goes, the keyboard goes to the first heading of the page');
 const eight=JSON.stringify({players:crowd.players.filter(p=>p.id[0]==='q').map(p=>p.id),clubs:[]});   // drawn as q8 … q3, with q2 and q1 held back
 pressed=stop(eight,'player:q5',crowd);
 check(pressed.left==='q8,q7,q6,q4,q3,q2'&&pressed.log.join()==='player:q4','In a list that holds rows back the keyboard still goes to the next row');
 pressed=stop(eight,'player:q3',crowd);
 check(pressed.left==='q8,q7,q6,q5,q4,q2'&&pressed.log.join()==='player:q2','And after its last shown row, to the row that comes into view');
 const profileStore=browserStore(),profile=openIn(profileStore,'player/p1',followed),profileLog=watch(profile);
 star(profile,'player:p1');star(profile,'player:p1');
 check(profileLog.join()==='player:p1,player:p1'&&profileStore.held.tt_follow==='{"players":[],"clubs":[]}','On a profile the keyboard stays on the star, followed or not');
 const noStar=openIn(browserStore('en',{tt_follow:five}),'home',followed),noStarLog=watch(noStar);
 star(noStar,'player:nobody');
 check(noStarLog.join()==='','A star for nobody on the page moves the keyboard nowhere');
}


const clubData=structuredClone(sample);
clubData.events.push({id:'ttscore-9001',name:'Old League',season:'2024-25',start_date:'2024-10-01'},{id:'ttscore-9002',name:'Cup <b>',season:'2025-26',start_date:'2026-01-10'});
clubData.clubs.push({id:'c3',name:'Third Club'});
clubData.players.push({id:'p3',name:'Third Opponent',club_id:'c1'});
clubData.rankings.push({id:'r9',player_id:'p3',category:'Men',date:'2026-02-03',rank:7,points:150,source_url:'https://app.ttscore.io/test'});
const fixture=(id,event,home,away,hs,as,date,group)=>({id,event_id:event,home_club_id:home,away_club_id:away,status:'completed',date,home_score:hs,away_score:as,source_url:`https://app.ttscore.io/tournament_groups_league.php?group=${group}&customer=24`});
clubData.fixtures=[fixture('f1','ttscore-777','c1','c2',4,1,'2026-02-03',55),fixture('f2','ttscore-777','c3','c1',4,2,'2026-02-10',55),
 fixture('f3','ttscore-9002','c1','c3',3,0,'2026-01-10',70),fixture('f4','ttscore-9001','c2','c1',1,4,'2024-11-01',40)];
clubData.standings=[row('55',1,4,'Test Club',{club_id:'c1'}),row('55',2,9,'Other Club',{club_id:'c2'}),row('55',3,4,'Third Club',{club_id:'c3'}),
 row('40',1,7,'Test Club',{club_id:'c1',event_id:'ttscore-9001',category:'Old Men'}),row('40',2,3,'Other Club',{club_id:'c2',event_id:'ttscore-9001',category:'Old Men'})];
clubData.club_players={c1:[['ttscore-777','p1',4,3],['ttscore-9002','p1',2,2],['ttscore-777','p3',3,0],['ttscore-9001','p1',5,1]]};
const club=render('club/c1',clubData,'en');
const metric=(label,value)=>club.html.includes(`<span>${label}</span><strong>${value}</strong>`);
check(club.html.includes('value="2025-26" selected')&&metric('Wins',2)&&metric('Losses',1),'Club page opens on its latest season');
check(club.html.includes('Team competitions · 2')&&club.html.includes('<strong>2=</strong><span class="smallmuted"> / 3</span></td><td class="opt">1</td><td class="opt">0</td><td class="opt">0</td><td><strong>4</strong></td><td>1–1</td>'),'League rows show the source position and the record in imported fixtures of that group');
check(club.html.includes('Cup &lt;b&gt;')&&!club.html.includes('Cup <b>')&&club.html.includes('<td>—</td><td class="opt">—</td><td class="opt">—</td><td class="opt">—</td><td>—</td><td>1–0</td>')&&club.html.indexOf('Cup &lt;b&gt;</a>')<club.html.indexOf('Α1 ΑΝΔΡΩΝ 2025-26</a>'),'Competitions without a published table show only the archive record, newest first');
check(club.html.includes('Players in team matches · 2')&&club.html.includes('<td class="opt">2</td><td>6</td><td><span class="score">5–1</span></td><td class="opt">83%</td>'),'Team match counts are summed per player for the season');
check(club.html.indexOf('✕ 2–4')>0&&club.html.indexOf('✕ 2–4')<club.html.indexOf('✓ 4–1')&&club.html.includes('✓ 3–0')&&!club.html.includes('4–2'),'Fixtures are shown from the club\'s side, newest first');
check(club.html.indexOf('#7 Men')>0&&club.html.indexOf('#7 Men')<club.html.indexOf('#15 Men'),'Roster follows the latest official ranking');
club.change('club-season','all');
check(club.html.includes('Team competitions · 3')&&club.html.includes('<strong>1</strong><span class="smallmuted"> / 2</span>')&&metric('Wins',3)&&club.html.includes('<td class="opt">3</td><td>11</td><td><span class="score">6–5</span></td><td class="opt">55%</td>')&&club.html.includes('<div class="smalltext">2024-25 · Old Men</div>'),'All seasons combine every competition and player count');
club.change('club-season','2024-25');
check(club.html.includes('Team competitions · 1')&&!club.html.includes('Cup &lt;b&gt;')&&metric('Wins',1)&&metric('Losses',0),'Season filter narrows competitions, players and fixtures');
const busy=structuredClone(clubData);busy.fixtures=Array.from({length:51},(_,i)=>fixture('b'+i,'ttscore-777','c1','c2',4,0,'2026-02-03',55));
const busyClub=render('club/c1',busy,'en');
check(busyClub.html.includes('Team fixtures · 51')&&busyClub.html.includes('id="page-next"')&&busyClub.html.includes('<span>Wins</span><strong>51</strong>'),'Long fixture lists paginate while totals stay complete');
check(render('club/c1',clubData,'el').html.includes('Αθλητές σε ομαδικούς αγώνες'),'Greek club page labels');
check(render('club/c3',clubData,'en').html.includes('Team competitions · 2')&&!render('club/c3',clubData,'en').html.includes('Players in team matches'),'Clubs without team match counts skip that section');
async function hostedChecks(){
 // The records page (#records, #records/<season>): the build makes the lists (record_tables in
 // build.py) and the page lays them out. Everything about it is checked in this one block.
 {
  const flush=()=>new Promise(resolve=>setImmediate(resolve));
  const day=d=>new Intl.DateTimeFormat('en-GB',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}).format(new Date(d+'T12:00:00Z'));
  const span=(from,to)=>from===to?day(from):`${day(from)} – ${day(to)}`;
  const main=html=>html.slice(html.indexOf('<main'),html.indexOf('</main>'));
  const panel=(html,title)=>{const at=html.indexOf(`<section class="white-panel"><h3>${title}</h3>`);return at<0?'':html.slice(at,html.indexOf('</section>',at))};
  const rows=part=>[...part.matchAll(/<li class="record-row"><span class="record-place">([^<]*)<\/span><div class="digest-main"><a class="listname" href="#(?:player|club)\/([^"]*)">([^<]*)<\/a>(?:<div class="listmeta">(.*?)<\/div>)?<\/div><div class="digest-value">(.*?)<\/div><\/li>/g)].map(m=>m.slice(1));
  // The longest run as a profile's form panel gives it: [dates, days, wins], or null when it lists none.
  const part=html=>'<span class="record-part">'+html+'</span>';
  const longestRun=part=>{const m=part.match(/Most match days in a row without a defeat in the archive[^<]*<span class="smallmuted form-span">([^<]*)<\/span><\/span><span><b>(\d+)<\/b> days? · <b>(\d+)<\/b> wins<\/span>/);return m?[m[1],Number(m[2]),Number(m[3])]:null};
  // The day rules exist twice: the profile's form panel here, and the build's port of it for the
  // list of runs. tests/form-days.json holds one set of matches and what both must make of it;
  // tests/test_build.py checks the port against the same file.
  const formDays=JSON.parse(fs.readFileSync(path.join(root,'tests','form-days.json'),'utf8'));
  const fixture=structuredClone(sample);
  fixture.players.push({id:'p3',name:'Third Player'},{id:'p4',name:'Fourth Player'},{id:'p5',name:'Fifth "<b>" Player'});
  fixture.matches=formDays.matches.map(row=>({...sample.matches[0],...Object.fromEntries(formDays.columns.map((key,i)=>[key,row[i]])),event_id:formDays.event}));
  for(const [id,want] of Object.entries(formDays.expected)){
   const part=formPart(render('player/'+id,fixture,'en').html),best=want.best;
   check(chips(part).join('|')===want.days.slice(-10).reverse().map(([date,won,lost])=>`${day(date)} ${won}–${lost}${lost?'':' unbeaten'} link`).join('|'),`The match days of ${id} in the shared fixture are those the build's port gives`);
   check(JSON.stringify(longestRun(part))===JSON.stringify(best&&[span(best[0],best[1]),best[2],best[3]]),`The longest run of ${id} in the shared fixture is the one the build's port gives`);
  }
  // The page itself, from lists as the build writes them: [place, player, ...].
  const recorded=structuredClone(fixture);
  recorded.records={format:'records-v1',seasons:['2025-26','S <1>/2'],tables:{
   '':{wins:[[1,'p1','2025-26',1234],[2,'p2','S <1>/2',7],[2,'p4','2025-26',7],[2,'p4','S <1>/2',7],[5,'p5','2025-26',1]],
       runs:[[1,'p4',3,4,'2026-03-05','2026-03-07'],[2,'p1',1,2,'2026-02-21','2026-02-21']],deciders:[[1,'p3',1]],comebacks:[[1,'p1',16],[1,'p3',16]]},
   '2025-26':{wins:[[1,'p1','2025-26',1234],[2,'p4','2025-26',7]],comebacks:[[1,'p3',2]]},
   'S <1>/2':{wins:[[1,'p2','S <1>/2',7],[1,'p4','S <1>/2',7]],runs:'none',deciders:[]}}};
  const all=render('records',recorded,'en'),allMain=main(all.html);
  check(all.context.document.title==='Records · Greek TT Archive'&&all.html.includes('<a href="#records" class="navlink active ">Records</a>')&&allMain.includes('<h1 class="pagetitle">Records</h1>')&&allMain.includes('says what is in the archive and no more'),'The records page is named in the title and the navigation, and says that it covers the archive only');
  check(render('home',recorded,'en').html.includes('<a class="light-btn" href="#records">Records</a>')&&render('home',sample,'en').html.includes('<a class="light-btn" href="#records">Records</a>'),'The home page links to the records');
  check(allMain.includes('<nav class="record-seasons" aria-label="Season"><a class="chip active" href="#records" aria-current="page">All seasons</a><a class="chip " href="#records/2025-26">2025-26</a><a class="chip " href="#records/S%20%3C1%3E%2F2">S &lt;1&gt;/2</a></nav>'),'Seasons are links, so each has an address; the one shown is marked, and a season\'s text is escaped');
  const winsPart=panel(allMain,'Most singles wins in a season');
  check(JSON.stringify(rows(winsPart))===JSON.stringify([
   ['1','p1','Γιώργος Παίκτης','<a class="digest-event" href="#records/2025-26">2025-26</a>','<b>1,234</b> wins'],
   ['2=','p4','Fourth Player','<a class="digest-event" href="#records/2025-26">2025-26</a>','<b>7</b> wins'],
   ['2=','p4','Fourth Player','<a class="digest-event" href="#records/S%20%3C1%3E%2F2">S &lt;1&gt;/2</a>','<b>7</b> wins'],
   ['2=','p2','Player Two','<a class="digest-event" href="#records/S%20%3C1%3E%2F2">S &lt;1&gt;/2</a>','<b>7</b> wins'],
   ['5','p5','Fifth &quot;&lt;b&gt;&quot; Player','<a class="digest-event" href="#records/2025-26">2025-26</a>','<b>1</b> win']]),'Season wins name the athlete, link the season and count the wins; level rows share a place and go by name, and names are escaped');
  check(JSON.stringify(rows(panel(allMain,'Most match days in a row without a defeat')))===JSON.stringify([['1','p4','Fourth Player',part('5 Mar 2026')+' – '+part('7 Mar 2026'),part('<b>3</b> days')+'<span class="record-sep"> · </span>'+part('<b>4</b> wins')],['2','p1','Γιώργος Παίκτης',part('21 Feb 2026'),part('<b>1</b> day')+'<span class="record-sep"> · </span>'+part('<b>2</b> wins')]]),'A run gives its days, its wins and its dates, as the profile does');
  check(JSON.stringify(rows(panel(allMain,'Most wins in matches that went to the final game')))===JSON.stringify([['1','p3','Third Player',undefined,'<b>1</b> win']])&&JSON.stringify(rows(panel(allMain,'Most wins from 0–2 down')).map(r=>r[0]+r[1]+r[4]))==='["1=p1<b>16</b> wins","1=p3<b>16</b> wins"]','Final-game wins and wins from two games down are counts beside the athlete');
  check(allMain.split('class="record-row"').length-1===10&&allMain.split('href="#player/').length-1===10&&allMain.split('<ol class="record-list" role="list">').length-1===4,'Every row of every list is on the page, and a row names one athlete and no opponent');
  check(allMain.includes('Best-of-five matches won 3–2 after losing the first two games.')&&allMain.includes('Each athlete&#39;s longest run, as on their profile.')&&allMain.includes('Only the matches in the archive count.')&&allMain.includes('Those level on a record share its place (=).')&&!allMain.includes('A run of match days without a defeat can span seasons'),'Each list says what it counts');
  const season=render('records/2025-26',recorded,'en'),seasonMain=main(season.html);
  check(season.context.document.title==='2025-26 · Records · Greek TT Archive'&&seasonMain.includes('<a href="#records">Records</a><span>›</span><span>2025-26</span>')&&seasonMain.includes('<h1 class="pagetitle">Records · 2025-26</h1>')&&seasonMain.includes('<a class="chip active" href="#records/2025-26" aria-current="page">2025-26</a>')&&seasonMain.includes('<a class="chip " href="#records">All seasons</a>'),'A season has a page of its own, named in the title and the trail');
  check(JSON.stringify(rows(panel(seasonMain,'Most singles wins in the season')))===JSON.stringify([['1','p1','Γιώργος Παίκτης',undefined,'<b>1,234</b> wins'],['2','p4','Fourth Player',undefined,'<b>7</b> wins']])&&rows(panel(seasonMain,'Most wins from 0–2 down')).length===1&&seasonMain.split('class="record-row"').length-1===3,'A season lists its own wins without repeating the season on each row');
  check(!seasonMain.includes('Most match days in a row')&&seasonMain.includes('so runs and reigns are listed only for the whole archive: <a class="text-link" href="#records">All seasons</a>'),'A season lists no runs and says where they are');
  const oddSeason=main(render('records/S%20%3C1%3E%2F2',recorded,'en').html);
  check(oddSeason.includes('<h1 class="pagetitle">Records · S &lt;1&gt;/2</h1>')&&rows(oddSeason).length===2&&oddSeason.split('<section class="white-panel">').length-1===1&&!oddSeason.includes('undefined'),'A list that is empty or not a list gets no panel');
  const missing=render('records/1999-00',recorded,'en');
  check(missing.html.includes('404')&&missing.context.document.title==='404 · Greek TT Archive'&&render('records/constructor',recorded,'en').html.includes('404'),'A season the archive does not know is not found');
  // The page for an address with nothing behind it says so. It used to borrow the empty state of a list ("Awaiting import").
  for(const [route,lang,title,text] of [['records/1999-00','en','Page not found','There is no page at this address. The link may be old or mistyped.'],['player/nobody','el','Η σελίδα δεν βρέθηκε','Δεν υπάρχει σελίδα σε αυτή τη διεύθυνση. Ο σύνδεσμος μπορεί να είναι παλιός ή λανθασμένος.'],['event/nothing','en','Page not found','There is no page at this address.'],['club/nothing','el','Η σελίδα δεν βρέθηκε','Ο σύνδεσμος μπορεί να είναι παλιός'],['nowhere','en','Page not found','The link may be old or mistyped.']]){
   const lost=render(route,recorded,lang).html,lostMain=main(lost);
   check(lostMain.includes(`<h1 class="empty-title">${title}</h1>`)&&lostMain.includes(text)&&lost.split('<h1').length-1===1,`An address with no page (${route}, ${lang}) says that the page was not found`);
   check(!lostMain.includes('Awaiting import')&&!lostMain.includes('Σε αναμονή εισαγωγής')&&!lostMain.includes('href="#about"')&&lostMain.includes('<a href="#home" class="text-link">'),`The page for ${route} does not say that results are awaited, and leads home`);
  }
  const greek=render('records',recorded,'el'),greekMain=main(greek.html);
  check(greek.context.document.title==='Ρεκόρ · Greek TT Archive'&&greek.html.includes('class="navlink active ">Ρεκόρ</a>')&&greekMain.includes('<h3>Περισσότερες νίκες απλού σε μία αγωνιστική περίοδο</h3>')&&greekMain.includes('<b>1.234</b> νίκες')&&greekMain.includes('<b>1</b> νίκη')&&greekMain.includes(part('<b>3</b> ημέρες')+'<span class="record-sep"> · </span>'+part('<b>4</b> νίκες'))&&greekMain.includes(part('<b>1</b> ημέρα')+'<span class="record-sep"> · </span>'+part('<b>2</b> νίκες'))&&greekMain.includes(part('5 Μαρ 2026')+' – '+part('7 Μαρ 2026'))&&greekMain.includes('>Όλες οι περίοδοι</a>')&&greekMain.includes('<h3>Περισσότερες νίκες από 0–2 σετ</h3>')&&greekMain.includes('μοιράζονται τη θέση (=)'),'Greek records page');
  check(main(render('records/2025-26',recorded,'el').html).includes('<h3>Περισσότερες νίκες απλού στην περίοδο</h3>')&&main(render('records/2025-26',recorded,'el').html).includes('οι σειρές και η πρώτη θέση εμφανίζονται μόνο για ολόκληρο το αρχείο: <a class="text-link" href="#records">Όλες οι περίοδοι</a>'),'Greek season page');
  for(const [label,records] of [['no lists',undefined],['lists of another format',{...recorded.records,format:'records-v0'}],['no tables',{format:'records-v1',seasons:['2025-26']}],['empty tables',{format:'records-v1',seasons:[],tables:{'':{}}}]]){
   const bare=render('records',{...recorded,records},'en');
   check(main(bare.html).includes('No record can be listed from the results imported so far.')&&!main(bare.html).includes('record-row')&&bare.html.includes('</main>')&&render('records/2025-26',{...recorded,records},'en').html.includes('404'),'A copy with '+label+' says so and lists nothing');
  }
  check(main(render('records',sample,'el').html).includes('Από τα αποτελέσματα που έχουν εισαχθεί δεν προκύπτει ακόμη κανένα ρεκόρ.'),'Greek empty records page');
  // The hosted page holds no lists: the route loads one file, the same whoever asks and whichever season is shown.
  const lean=structuredClone(recorded);delete lean.records;lean.matches=[];
  const file='records/records-0123456789abcdef01234567.json',payload={matches:[],doubles:[],fixtures:[],records:recorded.records};
  lean.meta={...lean.meta,partitions:{player:{},event:{},club:{},records:{'':file,'2025-26':file,'S <1>/2':file}}};
  const asked=[],serve=async url=>{asked.push(url);return {ok:true,json:async()=>payload}};
  const loading=render('records/2025-26',lean,'en',serve);
  check(loading.html.includes('Loading results')&&loading.context.document.title==='2025-26 · Records · Greek TT Archive'&&!loading.html.includes('record-row'),'The hosted records page waits for its file, and knows its season before the file arrives');
  await flush();
  check(asked.join()===file&&main(loading.html)===seasonMain,'Once loaded, the hosted season page is the same as the portable one');
  loading.context.location.hash='#records';loading.handlers.hashchange();
  check(asked.length===1&&main(loading.html)===allMain,'Changing season asks for nothing more');
  loading.context.location.hash='#home';loading.handlers.hashchange();loading.context.location.hash='#records/S%20%3C1%3E%2F2';loading.handlers.hashchange();
  check(asked.length===1&&main(loading.html)===oddSeason,'Coming back to the records uses the file already loaded');
  loading.context.location.hash='#records/1999-00';loading.handlers.hashchange();
  check(asked.length===1&&loading.html.includes('404')&&loading.context.document.title==='404 · Greek TT Archive','An unknown season asks for no file');
  const store={getItem:key=>key==='tt_lang'?'en':key==='tt_follow'?'{"players":["p1","p4"],"clubs":["c1"]}':null,setItem(){}};
  const followerAsked=[],follower=render('records',lean,'en',async url=>{followerAsked.push(url);return {ok:true,json:async()=>payload}},{localStorage:store});await flush();
  check(followerAsked.join()===file&&main(follower.html)===allMain,'What a visitor follows changes neither the request nor the page');
  const failed=render('records',lean,'en',async()=>({ok:false}));await flush();
  check(failed.html.includes('Results could not be loaded')&&!failed.html.includes('No record can be listed'),'A failed download of the lists is not shown as an archive without records');
  const unlisted=structuredClone(lean);delete unlisted.meta.partitions.records;
  check(main(render('records',unlisted,'en',()=>{throw new Error('nothing to ask for')}).html).includes('No record can be listed'),'A hosted copy without the file says there are no records and asks for nothing');
  // The page as built, whatever this week's data are. These checks run in the unattended weekly
  // refresh, so they ask no more of the data than the page does: a list may be missing or short,
  // and an id the page does not know is passed over.
  const builtPaths=(built.meta.partitions||{}).records,fromDist=async url=>({ok:true,json:async()=>JSON.parse(fs.readFileSync(path.join(root,'dist',url),'utf8'))});
  check(!('records' in built)&&builtPaths&&typeof builtPaths['']==='string'&&new Set(Object.values(builtPaths)).size===1&&/^records\/records-[0-9a-f]{24}\.json$/.test(builtPaths['']),'The hosted page as built holds no lists and names one file for every records route');
  const builtFile=JSON.parse(fs.readFileSync(path.join(root,'dist',builtPaths['']),'utf8')),builtRecords=builtFile.records;
  check(['matches','doubles','fixtures'].every(kind=>Array.isArray(builtFile[kind])&&!builtFile[kind].length)&&builtRecords.format==='records-v1'&&JSON.stringify(Object.keys(builtRecords.tables))===JSON.stringify(['',...builtRecords.seasons])&&JSON.stringify(Object.keys(builtPaths))===JSON.stringify(Object.keys(builtRecords.tables)),'The built file is shaped as the loader takes it, and the page\'s map names each season it holds');
  const whole=v=>Number.isInteger(v)&&v>0,text=v=>typeof v==='string'&&v.length>0,isoDay=/^\d{4}-\d{2}-\d{2}$/;
  const shapes={wins:r=>r.length===4&&text(r[2])&&whole(r[3]),runs:r=>r.length===6&&whole(r[2])&&whole(r[3])&&r[3]>1&&r[3]>=r[2]&&isoDay.test(r[4])&&isoDay.test(r[5])&&r[4]<=r[5],deciders:r=>r.length===3&&whole(r[2]),comebacks:r=>r.length===3&&whole(r[2])};
  const value={wins:r=>[r[3]],runs:r=>[r[2],r[3]],deciders:r=>[r[2]],comebacks:r=>[r[2]]};
  // Most wins in the archive and seasons without a defeat (career_and_unbeaten in build.py): the first is of the whole
  // archive only, a season lists its own unbeaten athletes, and the season still in play is one the file holds.
  Object.assign(shapes,{career:r=>r.length===3&&whole(r[2]),perfect:r=>r.length===4&&text(r[2])&&whole(r[3])&&r[3]>=10});Object.assign(value,{career:r=>[r[2]],perfect:r=>[r[3]]});
  check(Object.entries(builtRecords.tables).every(([scope,lists])=>!scope||!('career' in lists)&&(lists.perfect||[]).every(r=>r[2]===scope))&&(!('ongoing' in builtRecords)||builtRecords.seasons.includes(builtRecords.ongoing)||(builtRecords.tables[''].perfect||[]).every(r=>r[2]!==builtRecords.ongoing)),'Built career wins are of the whole archive only, a season lists its own unbeaten athletes, and the season in play is named as the file names seasons');
  // Unbeaten league campaigns: [place, club, team, competition, category, season, wins]; a row links its club.
  Object.assign(shapes,{unbeaten_teams:r=>r.length===7&&text(r[2])&&text(r[3])&&text(r[4])&&typeof r[5]==='string'&&whole(r[6])});Object.assign(value,{unbeaten_teams:r=>[r[6]]});
  let builtRows=0;
  for(const [scope,lists] of Object.entries(builtRecords.tables))for(const [kind,list] of Object.entries(lists)){
   builtRows+=list.length;
   const better=(a,b)=>value[kind](a).some((v,i)=>v!==value[kind](b)[i])&&value[kind](a).find((v,i)=>v!==value[kind](b)[i])>value[kind](b).find((v,i)=>v!==value[kind](a)[i]);
   check(shapes[kind]&&(scope===''||kind!=='runs')&&list.length>0&&list.length<=20&&list.every(r=>Array.isArray(r)&&whole(r[0])&&text(r[1])&&shapes[kind](r)&&(kind!=='wins'||!scope||r[2]===scope)),`Built ${kind} of ${scope||'the whole archive'}: every row has the shape the page reads`);
   check(list.every((r,i)=>r[0]===1+list.filter(o=>better(o,r)).length&&(!i||list[i-1][0]<=r[0])),`Built ${kind} of ${scope||'the whole archive'}: a place is one more than the rows that are better, and level rows share it`);
  }
  check(builtRows>0,'The built file lists at least one record');
  const builtName=new Map(built.players.map(p=>[p.id,p.name])),shown=v=>String(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  for(const scope of ['',...builtRecords.seasons.slice(0,1)]){
   const view=render('records'+(scope?'/'+encodeURIComponent(scope):''),built,'en',fromDist);await flush();
   const drawn=rows(main(view.html)),lists=builtRecords.tables[scope],expected=Object.entries(lists).flatMap(([kind,list])=>list.map(r=>[r[0],r[1],value[kind](r)]));
   check(drawn.length===expected.length&&!/undefined|NaN/.test(main(view.html))&&main(view.html).split('<section class="white-panel">').length-1===Object.keys(lists).length,`The built records of ${scope||'the whole archive'} render one row for each the build chose`);
   check(expected.every(([place,id,numbers])=>drawn.some(d=>parseInt(d[0],10)===place&&decodeURIComponent(d[1])===id&&(!builtName.has(id)||d[2]===shown(builtName.get(id)))&&JSON.stringify([...d[4].matchAll(/<b>([^<]*)<\/b>/g)].map(m=>Number(m[1].replace(/,/g,''))))===JSON.stringify(numbers))),`The built records of ${scope||'the whole archive'} show each row's place, athlete and count`);
  }
  // The runs the build lists are the ones the holders' own profiles show: the port and the page agree on the real data too.
  const holders=((builtRecords.tables[''].runs)||[]).filter(r=>builtName.has(r[1])&&built.meta.partitions.player[r[1]]).slice(0,3);
  for(const [,id,days,won,from,to] of holders){
   const profile=render('player/'+encodeURIComponent(id),built,'en',fromDist);await flush();
   check(JSON.stringify(longestRun(formPart(profile.html)))===JSON.stringify([span(from,to),days,won]),'The profile of '+id+' shows the run the records page lists for them');
  }
  // Unbeaten league campaigns (unbeaten_teams in build.py): teams that went through a finished league group
  // without a defeat, by wins. A row is [place, club, team, competition, category, season, wins].
  {
   const teams=structuredClone(recorded);
   teams.events.push({id:'L1',name:'Β ΤΟΠΙΚΟ <ΑΝΔΡΩΝ>',season:'2022-23',type:'league'},{id:'L2',name:'Α1 ΑΝΔΡΩΝ',season:'2025-26',type:'league'},{id:'L3',name:'Α2 ΓΥΝΑΙΚΩΝ',season:'2019-20',type:'league'});
   const top=[1,'c9','Team "<9>"','L1','ΑΝΔΡΕΣ','2022-23',1234],old=[2,'c8','Old Team','L3','ΓΥΝΑΙΚΕΣ','2019-20',18],now=[2,'c7','New Team','L2','ΑΝΔΡΕΣ','2025-26',18];
   const odd=[null,'row',[1,'c6'],[1,'','X','L1','ΑΝΔΡΕΣ','2022-23',3],[1,'c6','','L1','ΑΝΔΡΕΣ','2022-23',3],[1,'c6','X','L1','ΑΝΔΡΕΣ','2022-23','3'],[1,'c6','X','L1','ΑΝΔΡΕΣ','2022-23',0],['1','c6','X','L1','ΑΝΔΡΕΣ','2022-23',3]];
   const tables=teams.records.tables;
   teams.records={format:'records-v1',seasons:['2025-26','S <1>/2','2022-23','2019-20'],tables:{...tables,
    '':{...tables[''],unbeaten_teams:[top,old,now,...odd]},'2025-26':{...tables['2025-26'],unbeaten_teams:[now]},
    '2022-23':{unbeaten_teams:[top]},'2019-20':{unbeaten_teams:odd}}};
   const meta=(event,name,category,season)=>`<a class="digest-event" href="#event/${event}">${name}</a> · ${category}`+(season?` · <a class="digest-event" href="#records/${season}">${season}</a>`:'');
   const whole=main(render('records',teams,'en').html),listed=panel(whole,'Unbeaten league campaigns');
   check(JSON.stringify(rows(listed))===JSON.stringify([['1','c9','Team &quot;&lt;9&gt;&quot;',meta('L1','Β ΤΟΠΙΚΟ &lt;ΑΝΔΡΩΝ&gt;','ΑΝΔΡΕΣ','2022-23'),'<b>1,234</b>–0'],
    ['2=','c7','New Team',meta('L2','Α1 ΑΝΔΡΩΝ','ΑΝΔΡΕΣ','2025-26'),'<b>18</b>–0'],['2=','c8','Old Team',meta('L3','Α2 ΓΥΝΑΙΚΩΝ','ΓΥΝΑΙΚΕΣ','2019-20'),'<b>18</b>–0']]),'Unbeaten campaigns link the club under the team name the table gives, then the competition, category and season, with wins–0; level rows share a place, newest season first, and rows that do not fit are passed over');
   check(listed.includes('Teams that completed a league group without a defeat')&&whole.includes('<h3>Most singles wins in a season</h3>'),'The list says what it holds and stands beside the athletes\' lists');
   const only=render('records/2022-23',teams,'en'),onlyMain=main(only.html);
   check(!only.html.includes('404')&&onlyMain.includes('<h1 class="pagetitle">Records · 2022-23</h1>')&&onlyMain.includes('<a class="chip active" href="#records/2022-23" aria-current="page">2022-23</a>')&&JSON.stringify(rows(onlyMain))===JSON.stringify([['1','c9','Team &quot;&lt;9&gt;&quot;',meta('L1','Β ΤΟΠΙΚΟ &lt;ΑΝΔΡΩΝ&gt;','ΑΝΔΡΕΣ',''),'<b>1,234</b>–0']]),'A season with only league campaigns has its page, and a season page does not repeat the season');
   const both=main(render('records/2025-26',teams,'en').html);
   check(both.includes('<h3>Most singles wins in the season</h3>')&&rows(panel(both,'Unbeaten league campaigns')).length===1,'A season page shows its campaigns beside its athletes\' lists');
   check(!main(render('records/2019-20',teams,'en').html).includes('Unbeaten league campaigns')&&main(render('records/2019-20',teams,'en').html).includes('No record can be listed'),'A list of rows that do not fit draws no panel');
   const greek=main(render('records',teams,'el').html);
   check(greek.includes('<h3>Αήττητες πορείες σε πρωτάθλημα</h3>')&&greek.includes('<b>1.234</b>–0')&&greek.includes('Ομάδες που ολοκλήρωσαν έναν όμιλο πρωταθλήματος χωρίς ήττα'),'Greek unbeaten league campaigns');
   // As built: a season's campaigns are of that season, and no row names an athlete.
   check(Object.entries(builtRecords.tables).every(([scope,lists])=>!lists.unbeaten_teams||lists.unbeaten_teams.every(r=>(!scope||r[5]===scope)&&!builtName.has(r[1]))),'Built unbeaten league campaigns of a season are of that season and name clubs only');
  }
 }

 // Most singles wins in the archive and seasons without a defeat (career_and_unbeaten in build.py), drawn
 // from lists as the build writes them. records.ongoing names the archive's newest season, which may still be in play.
 {
  const main=html=>html.slice(html.indexOf('<main'),html.indexOf('</main>'));
  const panel=(html,title)=>{const at=html.indexOf(`<section class="white-panel"><h3>${title}</h3>`);return at<0?'':html.slice(at,html.indexOf('</section>',at))};
  const rows=part=>[...part.matchAll(/<li class="record-row"><span class="record-place">([^<]*)<\/span><div class="digest-main"><a class="listname" href="#player\/([^"]*)">([^<]*)<\/a>(?:<div class="listmeta">(.*?)<\/div>)?<\/div><div class="digest-value">(.*?)<\/div><\/li>/g)].map(m=>m.slice(1));
  const athletes=structuredClone(sample);
  athletes.players.push({id:'p3',name:'Third Player'});
  athletes.records={format:'records-v1',seasons:['2026-27','2025-26'],ongoing:'2026-27',tables:{
   '':{career:[[1,'p1',1234],[2,'p2',12],[2,'p3',12]],perfect:[[1,'p2','2025-26',34],[2,'p1','2026-27',12],[3,'p3','2025-26',11]]},
   '2026-27':{wins:[[1,'p1','2026-27',12]],perfect:[[1,'p1','2026-27',12]]},
   '2025-26':{perfect:[[1,'p2','2025-26',34],[2,'p3','2025-26',11]]}}};
  const allMain=main(render('records',athletes,'en').html),season=href=>`<a class="digest-event" href="#records/${href}">${href}</a>`;
  check(JSON.stringify(rows(panel(allMain,'Most singles wins in the archive')))===JSON.stringify([['1','p1','Γιώργος Παίκτης',undefined,'<b>1,234</b> wins'],['2=','p2','Player Two',undefined,'<b>12</b> wins'],['2=','p3','Third Player',undefined,'<b>12</b> wins']])&&allMain.includes('Every win in completed singles, all seasons and competitions together. Only the matches in the archive count.'),'Career wins name the athlete and count the wins, and say what they count');
  check(JSON.stringify(rows(panel(allMain,'Seasons without a defeat in singles')))===JSON.stringify([['1','p2','Player Two',season('2025-26'),'<b>34</b> wins'],['2','p1','Γιώργος Παίκτης',season('2026-27')+' · <span class="record-sofar">so far</span>','<b>12</b> wins'],['3','p3','Third Player',season('2025-26'),'<b>11</b> wins']]),'An unbeaten season links its season, and the season that may still be in play says so far');
  check(allMain.includes('with at least 10 wins. A match the archive does not hold as completed is not counted. The archive&#39;s newest season may still be in play, so it is marked so far.')&&allMain.indexOf('Most singles wins in the archive')<allMain.indexOf('Seasons without a defeat in singles'),'The unbeaten seasons say what they count and what they leave out');
  const playing=main(render('records/2026-27',athletes,'en').html),over=main(render('records/2025-26',athletes,'en').html);
  check(JSON.stringify(rows(panel(playing,'Without a defeat in singles in the season so far')))===JSON.stringify([['1','p1','Γιώργος Παίκτης',undefined,'<b>12</b> wins']])&&!playing.includes('record-sofar')&&!playing.includes('Most singles wins in the archive'),'The season that may still be in play says so far in its heading, and a season lists no career wins');
  check(rows(panel(over,'Without a defeat in singles in the season')).length===2&&!over.includes('so far</h3>')&&!over.includes('record-sofar'),'A season that is over has no so far');
  const unmarked=structuredClone(athletes);delete unmarked.records.ongoing;
  check(!main(render('records',unmarked,'en').html).includes('record-sofar')&&main(render('records/2026-27',unmarked,'en').html).includes('<h3>Without a defeat in singles in the season</h3>'),'A copy that names no season in play marks none');
  const greek=main(render('records',athletes,'el').html);
  check(greek.includes('<h3>Περισσότερες νίκες απλού στο αρχείο</h3>')&&greek.includes('<h3>Αγωνιστικές περίοδοι χωρίς ήττα στο απλό</h3>')&&greek.includes(' · <span class="record-sofar">ως τώρα</span>')&&greek.includes('<b>1.234</b> νίκες')&&main(render('records/2026-27',athletes,'el').html).includes('<h3>Χωρίς ήττα στο απλό στην περίοδο ως τώρα</h3>'),'Greek career wins and unbeaten seasons');
  const odd=structuredClone(athletes);odd.records.tables['']={career:'none',perfect:[[1,'p1','2026-27'],null,'row']};
  check(!/Most singles wins in the archive|Seasons without a defeat|undefined/.test(main(render('records',odd,'en').html)),'A list that is not a list, or rows that are short, get no panel');
 }
 // Reigns at number one on the records page (reignList in src/app.js), from ranking_reigns in build.py:
 // [place, player, category, lists, from, to, still], on the whole-archive page only. The panel and its
 // rows have classes of their own, so the checks above count the lists of record_tables alone.
 {
  const flush=()=>new Promise(resolve=>setImmediate(resolve));
  const main=html=>html.slice(html.indexOf('<main'),html.indexOf('</main>'));
  const panel=html=>{const at=html.indexOf('<section class="white-panel record-reigns">');return at<0?'':html.slice(at,html.indexOf('</section>',at))};
  const rows=part=>[...part.matchAll(/<li class="record-row reign-row"><span class="record-place">([^<]*)<\/span><div class="digest-main"><a class="listname" href="#player\/([^"]*)">([^<]*)<\/a><div class="listmeta">(.*?)<\/div><div class="listmeta">(.*?)<\/div><\/div><div class="digest-value">(.*?)<\/div><\/li>/g)].map(m=>m.slice(1));
  const part=html=>'<span class="record-part">'+html+'</span>',still=' · <span class="reign-still">still first on the newest list</span>';
  const reigned=structuredClone(sample);
  reigned.players.push({id:'p3',name:'Third <i>Player</i>',club_id:'c2'});
  // p2 is kept with Other Club, but their newest list names Test Club: the row follows the list, as the rest of the site does.
  reigned.rankings.push({id:'r3',player_id:'p2',category:'Women',date:'2026-02-03',rank:1,points:50,club_id:'c1',source_url:'https://app.ttscore.io/test'});
  const reigns=[[1,'p1','Νέοι Άνδρες',1234,'2022-01-31','2025-05-01',false],[2,'p3','Men',29,'2024-01-31','2026-11-30',true],[2,'p2','Women',29,'2024-01-31','2026-11-30',true],
   [2,'p2','Γυναίκες',29,'2024-01-31','2026-11-30',false],[5,'p1','Men',1,'2026-11-30','2026-11-30',true],'odd',[6,'p2'],[7,'p2','Men','x','2026-01-01','2026-01-01',false],[8,'p2','Men',3,'2026-1-1','2026-01-01',false]];
  reigned.records={format:'records-v1',seasons:['2025-26'],tables:{'':{deciders:[[1,'p1',3]]},'2025-26':{deciders:[[1,'p1',3]]}},reigns};
  const all=main(render('records',reigned,'en').html),reignPart=panel(all);
  check(reignPart.includes('<h3>Most ranking lists in a row at number one</h3>')&&reignPart.includes('so a run is counted in lists, not in weeks or months')&&reignPart.includes('newest list can still change at the source')&&!/today/i.test(reignPart),'The reigns panel says what it counts, in lists, and calls the newest list the newest list');
  check(JSON.stringify(rows(reignPart))===JSON.stringify([
   ['1','p1','Γιώργος Παίκτης','Νέοι Άνδρες · Test Club',part('31 Jan 2022')+' – '+part('1 May 2025'),'<b>1,234</b> lists'],
   ['2=','p2','Player Two','Γυναίκες · Test Club',part('31 Jan 2024')+' – '+part('30 Nov 2026'),'<b>29</b> lists'],
   ['2=','p2','Player Two','Women · Test Club',part('31 Jan 2024')+' – '+part('30 Nov 2026')+still,'<b>29</b> lists'],
   ['2=','p3','Third &lt;i&gt;Player&lt;/i&gt;','Men · Other Club',part('31 Jan 2024')+' – '+part('30 Nov 2026')+still,'<b>29</b> lists'],
   ['5','p1','Γιώργος Παίκτης','Men · Test Club',part('30 Nov 2026')+still,'<b>1</b> list']]),'A reign names the athlete, the category, the club of the athlete\'s newest list and the dates; level rows share a place and go by name, then category; a row that does not fit is left out');
  check(all.split('<section class="white-panel">').length-1===1&&all.split('class="record-row"').length-1===1&&all.split('<ol class="record-list" role="list">').length-1===2,'The reigns panel stands beside the other lists and is not counted among them');
  const season=main(render('records/2025-26',reigned,'en').html);
  check(!season.includes('record-reigns')&&!season.includes('reign-row')&&season.includes('<h1 class="pagetitle">Records · 2025-26</h1>'),'A season\'s page lists no reigns');
  const greek=panel(main(render('records',reigned,'el').html));
  check(greek.includes('<h3>Περισσότερες λίστες κατάταξης στη σειρά στην πρώτη θέση</h3>')&&greek.includes('<b>1.234</b> λίστες')&&greek.includes('<b>1</b> λίστα')&&greek.includes('<span class="reign-still">στην πρώτη θέση και στη νεότερη λίστα</span>')&&greek.includes(part('31 Ιαν 2022'))&&greek.includes('μετριέται σε λίστες και όχι σε εβδομάδες ή μήνες'),'Greek reigns panel');
  const only={format:'records-v1',seasons:[],tables:{'':{}},reigns:reigns.slice(0,1)};
  const alone=main(render('records',{...reigned,records:only},'en').html);
  check(rows(panel(alone)).length===1&&!alone.includes('No record can be listed'),'Reigns alone make a records page');
  for(const [label,records] of [['no reigns',{...only,reigns:undefined}],['an empty list of reigns',{...only,reigns:[]}],['reigns that are not a list',{...only,reigns:'none'}],['only rows that do not fit',{...only,reigns:reigns.slice(5)}],['lists of another format',{...only,format:'records-v0'}]]){
   const bare=main(render('records',{...reigned,records},'en').html);
   check(!bare.includes('record-reigns')&&bare.includes('No record can be listed from the results imported so far.'),'A copy with '+label+' lists no reigns and says there is no record');
  }
  // The hosted page loads them with the other lists, in the one file.
  const lean=structuredClone(reigned);delete lean.records;lean.matches=[];
  const file='records/records-0123456789abcdef01234567.json';
  lean.meta={...lean.meta,partitions:{player:{},event:{},club:{},records:{'':file,'2025-26':file}}};
  const loading=render('records',lean,'en',async()=>({ok:true,json:async()=>({matches:[],doubles:[],fixtures:[],records:reigned.records})}));
  await flush();
  check(panel(main(loading.html))===reignPart,'Once loaded, the hosted page shows the reigns the portable one does');
  // The page as built, whatever this week's lists are: the reigns may be missing or short, so only their shape is held.
  const builtPaths=(built.meta.partitions||{}).records,builtFile=builtPaths&&builtPaths['']?JSON.parse(fs.readFileSync(path.join(root,'dist',builtPaths['']),'utf8')):{};
  const builtReigns=(builtFile.records||{}).reigns;
  if(builtReigns!==undefined){
   const whole=v=>Number.isInteger(v)&&v>0,text=v=>typeof v==='string'&&v.length>0,isoDay=/^\d{4}-\d{2}-\d{2}$/,newest=built.meta.ranking_dates||{};
   const shown=v=>String(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
   check(Array.isArray(builtReigns)&&builtReigns.length>0&&builtReigns.length<=20&&builtReigns.every(r=>Array.isArray(r)&&r.length===7&&whole(r[0])&&text(r[1])&&text(r[2])&&whole(r[3])&&isoDay.test(r[4])&&isoDay.test(r[5])&&r[4]<=r[5]&&typeof r[6]==='boolean'),'Built reigns: every row has the shape the page reads');
   check(builtReigns.every((r,i)=>r[0]===1+builtReigns.filter(o=>o[3]>r[3]).length&&(!i||builtReigns[i-1][0]<=r[0])),'Built reigns: a place is one more than the reigns that are longer, and level reigns share it');
   check(builtReigns.every(r=>Array.isArray(newest[r[2]])&&newest[r[2]].filter(d=>d>=r[4]&&d<=r[5]).length===r[3]&&r[6]===(r[5]===newest[r[2]][0])),'Built reigns: a reign counts its category\'s lists from its first date to its last, and runs on exactly when it reaches the newest one');
   check(new Set(builtReigns.map(r=>r[1]+'\n'+r[2])).size===builtReigns.length,'Built reigns: an athlete is listed once in a category');
   const view=render('records',built,'en',async url=>({ok:true,json:async()=>JSON.parse(fs.readFileSync(path.join(root,'dist',url),'utf8'))}));await flush();
   const drawn=rows(panel(main(view.html)));
   check(drawn.length===builtReigns.length&&!/undefined|NaN/.test(panel(main(view.html))),'The built reigns render one row for each the build chose');
   check(builtReigns.every(r=>drawn.some(d=>parseInt(d[0],10)===r[0]&&decodeURIComponent(d[1])===r[1]&&d[3].split(' · ')[0]===shown(r[2])&&d[5].startsWith('<b>'+r[3].toLocaleString('en-US')+'</b>')&&d[4].includes('reign-still')===r[6]&&(!r[6]||d[4].endsWith(still)))),'The built reigns show each row\'s place, athlete, category, count and whether it runs on');
  }
 }
 // The archive in numbers at the top of the records page (archive_numbers in build.py): counts with
 // no names, as a row of stat tiles. The page works out the shares; everything about it is checked here.
 {
  const flush=()=>new Promise(resolve=>setImmediate(resolve));
  const main=html=>html.slice(html.indexOf('<main'),html.indexOf('</main>'));
  const strip=html=>{const at=html.indexOf('<section class="record-numbers"');return at<0?'':html.slice(at,html.indexOf('</section>',at)+10)};
  const plain=v=>(v||'').replace(/<[^>]+>/g,'');
  const tiles=part=>[...part.matchAll(/<div class="number-tile[^"]*"><dt>(.*?)<\/dt><dd class="number-value">(.*?)<\/dd>(?:<dd class="number-sub">(.*?)<\/dd>)?<\/div>/g)].map(m=>[plain(m[1]),plain(m[2]),plain(m[3])]);
  const numbers={'':{games:319369,points:5660888,past_ten:37789,best_of_five:[53362,22292,13833],from_two_down:[2320,65523]},
   '2025-26':{games:47303,points:840086,past_ten:5677,best_of_five:[7752,3314,2134],from_two_down:[358,9611]}};
  const counted=structuredClone(sample);
  counted.records={format:'records-v1',seasons:['2025-26','2024-25'],tables:{'':{wins:[[1,'p1','2025-26',3]]},'2025-26':{wins:[[1,'p1','2025-26',3]]},'2024-25':{wins:[[1,'p2','2024-25',2]]}},numbers};
  const all=main(render('records',counted,'en').html);
  check(JSON.stringify(tiles(strip(all)))===JSON.stringify([['Games','319,369',''],['Points','5,660,888','17.7 a game'],['Games past 10–10','11.8%','37,789 games'],
   ['Turned around from 0–2','3.5%','2,320 of 65,523 best-of-five matches at 2–0'],['Best-of-five matches','3–0 60%3–1 25%3–2 15%','89,487 matches']]),'The archive in numbers gives each count and share in English');
  check(strip(all).includes('<h3 id="record-numbers-title">The archive in numbers</h3>')&&strip(all).includes('not every match ever played')&&all.indexOf('<nav class="record-seasons"')<all.indexOf('<section class="record-numbers"')&&all.indexOf('<section class="record-numbers"')<all.indexOf('<div class="records-grid">'),'The strip stands after the season chips and above the lists, and says what it counts');
  check(all.split('<section class="white-panel">').length-1===1&&!/\b(Γιώργος|Player Two|p1|p2)\b/.test(strip(all)),'The strip is no list and names no one');
  const greek=main(render('records',counted,'el').html);
  check(JSON.stringify(tiles(strip(greek)))===JSON.stringify([['Σετ','319.369',''],['Πόντοι','5.660.888','17,7 ανά σετ'],['Σετ πέρα από το 10–10','11,8%','37.789 σετ'],
   ['Ανατροπές από 0–2','3,5%','2.320 από 65.523 αγώνες στα τρία νικηφόρα σετ με 2–0'],['Αγώνες στα τρία νικηφόρα σετ','3–0 60%3–1 25%3–2 15%','89.487 αγώνες']])&&strip(greek).includes('>Το αρχείο σε αριθμούς</h3>'),'The archive in numbers in Greek, with Greek number formats');
  const season=main(render('records/2025-26',counted,'en').html);
  check(strip(season).includes('>The season in numbers</h3>')&&JSON.stringify(tiles(strip(season)).map(t=>t[1]))===JSON.stringify(['47,303','840,086','12.0%','3.7%','3–0 59%3–1 25%3–2 16%']),'A season page gives that season\'s own figures, its whole shares adding up to 100');
  check(!strip(main(render('records/2024-25',counted,'en').html))&&main(render('records/2024-25',counted,'en').html).includes('record-row'),'A season the build gave no figures for shows its lists without a strip');
  // Whole shares always add up to 100, each within one point of the exact share.
  const shares=five=>{const c=structuredClone(counted);c.records.numbers={'':{games:1000,points:18000,best_of_five:five}};const v=tiles(strip(main(render('records',c,'en').html))).find(t=>t[0]==='Best-of-five matches');return v?[...v[1].matchAll(/(\d+)%/g)].map(m=>Number(m[1])):null};
  for(const five of [[1,1,1],[2,1,0],[0,0,7],[1,2,4],[333,333,334],[5,5,1],[1,0,0],[999,1,1],[1,1,998]]){
   const got=shares(five),total=five.reduce((a,b)=>a+b,0);
   check(got&&got.reduce((a,b)=>a+b,0)===100&&got.every((v,i)=>Math.abs(v-five[i]*100/total)<1),`Best-of-five shares of ${five} add up to 100`);
  }
  // An older file, a missing or odd count: no strip, or no tile, never a broken one.
  const odd=v=>{const c=structuredClone(counted);c.records.numbers=v;return main(render('records',c,'en').html)};
  for(const [label,value] of [['no figures',undefined],['figures of another shape','x'],['a scope of another shape',{'':[1,2]}],['no games',{'':{games:0,points:0}}],['games not counted',{'':{games:-1,points:10}}],['a fraction',{'':{games:1.5,points:10}}],['points as text',{'':{games:10,points:'100'}}],['only a season',{'2025-26':numbers['2025-26']}],['an inherited key',Object.create({'':numbers['']})]]){
   const page=odd(value);
   check(!strip(page)&&page.includes('record-row')&&!/undefined|NaN/.test(page),'With '+label+' the records page shows its lists and no strip');
  }
  for(const [label,extra,shown] of [['more games past 10–10 than games',{past_ten:11},2],['a result list of two',{best_of_five:[1,2]},2],['no best-of-five match',{best_of_five:[0,0,0]},2],['more turned than led',{from_two_down:[3,2]},2],['no lead of 2–0',{from_two_down:[0,0]},2],['a count as text',{past_ten:'1',from_two_down:['1',2]},2],['every figure',{past_ten:1,best_of_five:[1,1,1],from_two_down:[1,2]},5]]){
   const page=odd({'':{games:10,points:180,...extra}});
   check(tiles(strip(page)).length===shown&&!/undefined|NaN|Infinity/.test(page),'With '+label+' the strip gives '+shown+' tiles');
  }
  check(!strip(main(render('records',{...counted,records:{...counted.records,format:'records-v0'}},'en').html)),'A file of another format shows no strip');
  // The figures as built, whatever this week's data are: the strip shows the counts the build made, or none.
  const paths=(built.meta.partitions||{}).records,file=paths&&JSON.parse(fs.readFileSync(path.join(root,'dist',paths['']),'utf8')).records;
  const fromDist=async url=>({ok:true,json:async()=>JSON.parse(fs.readFileSync(path.join(root,'dist',url),'utf8'))});
  for(const scope of ['',...((file&&file.seasons)||[]).slice(0,1)]){
   const want=file&&file.numbers&&file.numbers[scope];
   const view=render('records'+(scope?'/'+encodeURIComponent(scope):''),built,'en',fromDist);await flush();
   const got=tiles(strip(main(view.html)));
   check(want?got.length>=2&&got[0][1]===want.games.toLocaleString('en-US')&&got[1][1]===want.points.toLocaleString('en-US')&&!/undefined|NaN|Infinity/.test(strip(main(view.html))):!got.length,`The built figures of ${scope||'the whole archive'} are the ones the strip shows`);
   if(want)check(Object.entries(want).every(([key,v])=>['games','points','past_ten','best_of_five','from_two_down'].includes(key)&&[].concat(v).every(n=>Number.isInteger(n)&&n>=0)),`The built figures of ${scope||'the whole archive'} are whole counts only`);
  }
 }
 const hosted=structuredClone(sample);
 hosted.meta={...hosted.meta,verified_results:123,table_counts:{doubles:4},event_match_counts:{'ttscore-777':1},
  partitions:{player:{p1:'records/p1.json',p2:'records/p2.json'},event:{'ttscore-777':'records/e1.json'},club:{c1:'records/c1.json'}}};
 hosted.matches=[];hosted.doubles=[];hosted.fixtures=[];
 const payload={matches:sample.matches,doubles:[],fixtures:sample.fixtures};
 const flush=()=>new Promise(resolve=>setImmediate(resolve));
 check(render('home',hosted,'en').html.includes('>123</div>'),'Hosted home retains whole-archive totals without fetching results');
 const pending=[];
 const view=render('player/p1',hosted,'en',url=>new Promise(resolve=>pending.push({url,resolve})));
 check(view.html.includes('Loading results')&&!view.html.includes('No imported'),'Loading is distinct from an empty history');
 view.context.location.hash='#player/p2';view.handlers.hashchange();
 pending[0].resolve({ok:true,json:async()=>payload});await flush();
 check(view.html.includes('Loading results'),'Stale player request cannot replace the current route');
 pending[1].resolve({ok:true,json:async()=>payload});await flush();
 check(view.html.includes('Player Two')&&view.html.includes('✕ 1–3'),'Hosted profile loads the complete player history with oriented scores');
 view.context.location.hash='#home';view.handlers.hashchange();
 check(view.html.includes('>123</div>'),'Navigation preserves global counts after loading a subset');
 view.context.location.hash='#player/p2';view.handlers.hashchange();
 check(pending.length===2&&!view.html.includes('Loading results'),'Revisiting a loaded profile uses its cached result file');
 // Back to a page whose results have to be fetched again (after a reload, say): the saved place is
 // kept while "Loading results" shows and applied when the page itself is drawn.
 {
  const trail={state:null,replaceState(s){this.state=s}},waiting=[];
  const slow=render('home',hosted,'en',url=>new Promise(resolve=>waiting.push({url,resolve})),{history:trail});
  const jumps=[];slow.context.window.scrollTo=o=>{jumps.push(o.top)};
  trail.state={place:{hash:'#event/ttscore-777',y:650,s:{eventTab:'matches',phaseFilter:'all'}}};
  slow.context.location.hash='#event/ttscore-777';slow.handlers.hashchange();
  check(slow.html.includes('Loading results')&&waiting.length===1&&!jumps.length,'While a page that Back returns to is loading, its saved place is not yet used');
  waiting[0].resolve({ok:true,json:async()=>payload});await flush();await flush();
  check(!slow.html.includes('Loading results')&&jumps.length===1&&jumps[0]===650,'Once it has loaded, the page is shown at the saved place');
  trail.state=null;slow.context.location.hash='#home';slow.handlers.hashchange();
  trail.state={place:{hash:'#player/p1',y:900,s:{}}};slow.context.location.hash='#player/p1';slow.handlers.hashchange();
  trail.state=null;slow.context.location.hash='#about';slow.handlers.hashchange();
  const left=jumps.length;waiting[1].resolve({ok:true,json:async()=>payload});await flush();await flush();
  check(waiting.length===2&&jumps.length===left&&jumps[left-1]===0&&slow.html.includes('About'),'A place saved for a page that was left before it loaded is dropped');
 }
 const failed=render('event/ttscore-777',hosted,'en',async()=>({ok:false}));await flush();
 check(failed.html.includes('Results could not be loaded')&&!failed.html.includes('No imported'),'Failed downloads cannot masquerade as missing historical results');
 const compare=render('h2h/p2/p1',hosted,'en',async()=>({ok:true,json:async()=>payload}));await flush();
 const requested=[];
 const oneSide=render('h2h/-/p1',hosted,'en',async url=>{requested.push(url);return {ok:true,json:async()=>payload};});await flush();
 check(requested.length===1&&requested[0]===hosted.meta.partitions.player.p1&&oneSide.html.includes('href="#h2h/p2/p1"'),'Hosted H2H loads the one chosen athlete and offers their opponents on the empty side');
 const hostedFixed=structuredClone(hosted);hostedFixed.meta.identity_corrections={players:{'httf-12340':'p1'},clubs:{}};
 const viaOldLink=render('player/httf-12340',hostedFixed,'en',async url=>{requested.push(url);return {ok:true,json:async()=>payload};});await flush();
 check(requested[1]===hosted.meta.partitions.player.p1&&viaOldLink.html.includes('Reg. 12340'),'A hosted link to a merged registration number loads the kept athlete\'s file');
 check(render('about',hostedFixed,'en').html.includes('href="identity-corrections.json" download'),'The hosted About page offers the identity corrections file');
 check(compare.html.includes('Player Two · 0')&&compare.html.includes('✕ 1–3'),'Hosted H2H uses complete first-player history and excludes walkovers');
 // Ranking curves: the official rankings of up to five athletes on one chart, at an address of its own.
 {
  const pos=(id,player,category,date,rank,points)=>({id,player_id:player,category,date,rank,points,source_url:'https://app.ttscore.io/test'});
  const curves=structuredClone(sample);
  curves.players.push({id:'p3',name:'Third <b>Woman',club_id:'c1'},{id:'p4',name:'Never Ranked',club_id:'c2'},{id:'p5',name:'Fifth'},{id:'p6',name:'Sixth'},{id:'p7',name:'Seventh'});
  // Five Men lists. p1 is in all of them and was a Boy on two; p2 misses the fourth, a gap in a history; p3 is in the Women lists only.
  curves.rankings=[
   pos('a0','p1','Men','2024-06-30',40,60),pos('a1','p1','Men','2025-01-31',20,100),pos('a2','p1','Men','2025-02-28',18,120),pos('a3','p1','Men','2025-03-31',15,150),pos('a4','p1','Men','2025-04-30',15,150),
   pos('b1','p1','Boys','2025-01-31',2,100),pos('b2','p1','Boys','2025-02-28',1,120),
   pos('c1','p2','Men','2025-01-31',30,80),pos('c2','p2','Men','2025-02-28',31,80),pos('c4','p2','Men','2025-04-30',25,95.5),
   pos('d2','p3','Women','2025-02-28',4,300),pos('d3','p3','Women','2025-03-31',3,310)];
  const lines=html=>[...html.matchAll(/<polyline class="curve-line cv(\d)" points="([^"]*)"/g)].map(m=>m[1]+':'+m[2].split(' ').length).join(' ');
  const marks=(html,slot,quiet='')=>html.split(`<i class="curve-mark cv${slot}${quiet}" style=`).length-1;
  const chips=html=>(html.match(/<li class="curve-chip">/g)||[]).length;
  const empty=render('curves',curves,'en');
  check(empty.html.includes('id="h2h-search1"')&&empty.html.includes('Type a name or registration number')&&!empty.html.includes('curve-panel')&&empty.context.document.title==='Ranking curves · Greek TT Archive','With nobody chosen the page is a search and draws nothing');
  check(empty.html.includes('<a href="#h2h" class="navlink active '),'The page belongs to head to head in the navigation');
  const pair=render('curves/p1/p2',curves,'en');
  check(pair.context.document.title==='Γιώργος Παίκτης – Player Two · Ranking curves · Greek TT Archive','A comparison names its athletes in the page title');
  check(lines(pair.html)==='0:5 1:2'&&marks(pair.html,1)===3,'A line stops where its athlete is missing from a published list: the point after the gap stands alone');
  check(pair.html.includes('<td>31 Mar 2025</td><td>150</td><td><span aria-hidden="true">—</span><span class="sr-only">not listed</span></td>')&&pair.html.includes('All values as a table · 5'),'The table gives every value and says where an athlete was not listed');
  check(pair.html.includes('<td>#15 Men</td><td><strong>150</strong> · 30 Apr 2025</td><td><strong>150</strong> · 31 Mar 2025</td>')&&pair.html.includes('<td>#25 Men</td><td><strong>95.5</strong> · 30 Apr 2025</td><td><strong>95.5</strong> · 30 Apr 2025</td>'),'Each athlete has their lists, their latest points and their most points in the archive, on the day first reached');
  check(pair.html.includes('class="curve-key cv0"')&&pair.html.includes('class="curve-key cv1"')&&pair.html.includes('<circle cx="17" cy="6" r="4"/>')&&pair.html.includes('<rect x="13"'),'Each line has a key of its own: a dash pattern and a marker, not colour alone');
  // How far down the plot an athlete's newest marker sits.
  const top=(html,slot)=>Number([...html.matchAll(new RegExp(`curve-mark cv${slot}" style="left:[\\d.]+%;top:([\\d.]+)%`,'g'))].pop()[1]);
  check(top(pair.html,0)<top(pair.html,1),'More points sit higher');
  check(pair.html.includes('href="#curves/p2" aria-label="Remove Γιώργος Παίκτης"')&&pair.html.includes('href="#curves/p1" aria-label="Remove Player Two"')&&pair.html.includes('href="#h2h/p1/p2"'),'Each athlete can be removed by a link, and a pair links to its head to head');
  check(!pair.html.includes('tabindex')&&pair.html.includes('role="img" aria-label="Line chart. The same values are in the tables that follow. Γιώργος Παίκτης, Player Two"'),'The plot adds no tab stops: the tables are the way in by keyboard and screen reader');
  check(!pair.html.includes('No list in the archive holds')&&pair.html.includes('A line joins consecutive published lists only'),'Two athletes of one list get no warning, and the chart says how lines are drawn');
  typeInto(pair,'h2h-search1','third');
  check(pair.html.includes('href="#curves/p1/p2/p3"')&&pair.html.includes('Third &lt;b&gt;Woman')&&!pair.html.includes('Third <b>Woman'),'The search adds an athlete by link and escapes names');
  typeInto(pair,'h2h-search1','player');
  check(!pair.html.includes('href="#curves/p1/p2/p2"')&&!pair.html.includes('href="#curves/p1/p2/p1"')&&pair.html.includes('There are no records'),'Athletes already compared are not offered again');
  {
   // The picker names an athlete's club by the rule of every other label: the newest list's club.
   const movedCurves=structuredClone(curves);movedCurves.rankings.find(r=>r.player_id==='p3'&&r.date==='2025-03-31').club_id='c2';
   const picker=render('curves/p1',movedCurves,'en');typeInto(picker,'h2h-search1','third');
   const offered=(picker.html.match(/<a class="search-hit" href="#curves\/p1\/p3">.*?<\/a>/)||[''])[0];
   check(offered.includes('Other Club')&&!offered.includes('Test Club'),'The picker of ranking curves shows the club the newest list names');
  }
  pair.click('range-3m');
  check(lines(pair.html)==='0:4 1:2'&&pair.html.includes('4/5 snapshots in range')&&pair.html.includes('id="range-3m" class="active" aria-pressed="true"'),'The range buttons narrow the chart and its table');
  const mixed=render('curves/p1/p3',curves,'en');
  check(mixed.html.includes('No list in the archive holds all of these athletes; their points belong to different lists.')&&mixed.html.includes('<td>#3 Women</td>')&&mixed.html.includes('Third &lt;b&gt;Woman: <b>310</b> · #3 Women')&&!mixed.html.includes('<b>Woman'),'Athletes of different lists are drawn with their lists named and a note that no list holds them all');
  const listed=render('curves/p1/p2/p3?list=Men',curves,'en');
  check(listed.html.includes('<h3>Ranking position over time · Men</h3>')&&listed.html.includes(' aria-current="true">Men</a>')&&!listed.html.includes(' aria-current="true">Points</a>')&&lines(listed.html)==='0:5 1:2','A list in the address compares positions in that list');
  check(top(listed.html,0)<top(listed.html,1)&&listed.html.includes('>#15</span>')&&listed.html.includes('>#40</span>')&&listed.html.indexOf('>#15</span>')<listed.html.indexOf('>#40</span>'),'A better position sits higher');
  check(listed.html.includes('<td><strong>#15</strong> · 30 Apr 2025</td><td><strong>#15</strong> · 31 Mar 2025</td>')&&listed.html.includes('<td colspan="2">Not found in this list in the archive</td>')&&!listed.html.includes('No list in the archive holds'),'In a list, an athlete who was never in it is named as such and draws no line');
  check(listed.html.includes('href="#curves/p2/p3?list=Men"')&&listed.html.includes('href="#curves/p1/p2/p3"')&&listed.html.includes('href="#curves/p1/p2/p3?list=Women"'),'Removing an athlete keeps the list; other lists and points are links');
  check(listed.html.includes('Player Two: <b>#30</b> · 80 points'),'Pointing at a date names each athlete\'s position and points');
  const elsewhere=render('curves/p1/p2?list=Nope',curves,'en');
  check(elsewhere.html.includes(' aria-current="true">Points</a>')&&elsewhere.html.includes('<h3>Ranking points over time</h3>')&&elsewhere.html.includes('href="#curves/p2"'),'A list none of the athletes was in falls back to points');
  const boys=render('curves/p1/p2?list=Boys',curves,'en');
  check(lines(boys.html)==='0:2'&&boys.html.includes('All values as a table · 2')&&boys.html.includes('>#1</span>')&&!boys.html.includes('>#0</span>'),'A short list history is drawn on whole positions from the first');
  const unranked=render('curves/p1/p4',curves,'en');
  check(lines(unranked.html)==='0:5'&&unranked.html.includes('<td colspan="3">No official ranking in the archive</td>'),'An athlete with no ranking stays in the comparison and is said to have none');
  const nobody=render('curves/p4',curves,'en');
  check(!nobody.html.includes('rchart-body')&&nobody.html.includes('No official ranking in the archive')&&nobody.html.includes('Add another athlete to compare.'),'One athlete with no ranking draws no chart');
  check(chips(render('curves/p1/p1/missing/p2',curves,'en').html)===2,'An athlete repeated in the address counts once, and an unknown one not at all');
  const full=render('curves/p1/p2/p3/p4/p5/p6/p7',curves,'en');
  check(chips(full.html)===5&&!full.html.includes('h2h-search1')&&full.html.includes('Up to five athletes; remove one to add another.')&&!full.html.includes('#player/p6'),'Five athletes at most are compared');
  const merged=structuredClone(curves);merged.meta.identity_corrections={players:{'httf-12340':'p1'},clubs:{}};
  check(render('curves/httf-12340/p2',merged,'en').html.includes('href="#curves/p2" aria-label="Remove Γιώργος Παίκτης"'),'A merged registration number in the address opens the kept athlete');
  const greek=render('curves/p1/p2',curves,'el');
  check(greek.html.includes('<h1 class="pagetitle">Σύγκριση κατάταξης</h1>')&&greek.html.includes('aria-label="Αφαίρεση: Player Two"')&&greek.html.includes('εκτός λίστας')&&greek.html.includes('Η γραμμή ενώνει μόνο διαδοχικές δημοσιευμένες λίστες')&&greek.html.includes('Περισσότεροι βαθμοί στο αρχείο')&&greek.context.document.title==='Γιώργος Παίκτης – Player Two · Σύγκριση κατάταξης · Greek TT Archive','Greek comparison labels');
  // A long history: only the end of each line and a point with no line to either side keep a marker.
  const long=structuredClone(curves),months=Array.from({length:30},(_,i)=>`${2023+Math.floor(i/12)}-${String(i%12+1).padStart(2,'0')}-28`);
  long.rankings=months.flatMap((d,i)=>[pos('x'+i,'p1','Men',d,5,1000+i),...(i===10||i===12?[]:[pos('y'+i,'p2','Men',d,9,500+i)])]);
  const dense=render('curves/p1/p2',long,'en');
  check(lines(dense.html)==='0:30 1:10 1:17'&&marks(dense.html,0)===1&&marks(dense.html,0,' quiet')===29&&marks(dense.html,1)===2&&marks(dense.html,1,' quiet')===26,'A long line keeps a marker at its end and on a point that stands alone between two gaps');
  check(render('player/p1',curves,'en').html.includes('href="#curves/p1">Compare rankings with other athletes →</a>')&&!render('player/p4',curves,'en').html.includes('#curves/'),'A profile with a ranking opens the comparison with its athlete');
  check(render('h2h/p2/p1',curves,'en').html.includes('href="#curves/p2/p1">The ranking of both over time →</a>')&&!render('h2h/p2',curves,'en').html.includes('#curves/'),'Head to head links to the ranking curves of its pair');
  // Hosted: the page holds the newest list of each category only; an athlete's history is in their own file.
  const newest={Men:'2025-04-30',Boys:'2025-02-28',Women:'2025-03-31'};
  const hostedCurves=structuredClone(curves);hostedCurves.matches=[];hostedCurves.doubles=[];hostedCurves.fixtures=[];
  hostedCurves.rankings=curves.rankings.filter(r=>r.date===newest[r.category]);
  hostedCurves.meta={...hostedCurves.meta,partitions:{player:{p1:'records/c-p1.json',p2:'records/c-p2.json',p3:'records/c-p3.json'},event:{},club:{}},
   ranking_dates:{Boys:['2025-02-28','2025-01-31'],Men:['2025-04-30','2025-03-31','2025-02-28','2025-01-31','2024-06-30'],Women:['2025-03-31','2025-02-28']}};
  const files=Object.fromEntries(['p1','p2','p3'].map(id=>['records/c-'+id+'.json',{matches:[],doubles:[],fixtures:[],rankings:curves.rankings.filter(r=>r.player_id===id)}]));
  const asked=[],serve=async url=>{asked.push(url);return {ok:true,json:async()=>files[url]};};
  const waitingFor=[];
  const slow=render('curves/p1/p2',hostedCurves,'en',url=>new Promise(resolve=>waitingFor.push({url,resolve})));
  check(slow.html.includes('Loading ranking history')&&!slow.html.includes('curve-panel')&&chips(slow.html)===2&&waitingFor.map(w=>w.url).join()==='records/c-p1.json,records/c-p2.json','The hosted comparison asks for one file per athlete, the one their profile loads, and says it is loading');
  waitingFor[0].resolve({ok:true,json:async()=>files[waitingFor[0].url]});await flush();
  check(slow.html.includes('Loading ranking history')&&!slow.html.includes('curve-panel'),'Nothing is drawn until every athlete\'s history is here');
  waitingFor[1].resolve({ok:true,json:async()=>files[waitingFor[1].url]});await flush();
  check(lines(slow.html)==='0:5 1:2'&&slow.html.includes('All values as a table · 5')&&!slow.html.includes('Loading ranking history'),'The hosted comparison draws each athlete\'s whole history from their file');
  slow.context.location.hash='#curves/p2/p1';slow.handlers.hashchange();
  check(waitingFor.length===2&&lines(slow.html)==='0:2 1:5','An athlete already loaded is not asked for again');
  const alone=render('curves/p2',hostedCurves,'en',serve);await flush();
  check(lines(alone.html)==='0:2'&&marks(alone.html,0)===3&&asked.join()==='records/c-p2.json','Alone, an athlete\'s gap is known from the dates the build lists for each category');
  const away=[],leaving=render('curves/p1/p3',hostedCurves,'en',url=>new Promise(resolve=>away.push({url,resolve})));
  leaving.context.location.hash='#about';leaving.handlers.hashchange();
  const about=leaving.html;
  for(const w of away)w.resolve({ok:true,json:async()=>files[w.url]});await flush();
  check(away.length===2&&leaving.html===about&&!about.includes('curve-'),'A file that arrives after the visitor has left redraws nothing');
  leaving.context.location.hash='#curves/p1/p3';leaving.handlers.hashchange();
  check(away.length===2&&lines(leaving.html)==='0:5 1:2','and is there when they come back');
  const broken=render('curves/p1/p2',hostedCurves,'en',async url=>url.endsWith('p2.json')?{ok:false}:{ok:true,json:async()=>files[url]});await flush();
  check(broken.html.includes('Ranking history could not be loaded. Reload the page to try again.')&&broken.html.includes('id="archive-reload"')&&broken.html.includes('role="alert"')&&!broken.html.includes('curve-panel')&&chips(broken.html)===2,'A file that fails is said to have failed and is never drawn as an empty history');
  const invalid=render('curves/p1',hostedCurves,'en',async()=>({ok:true,json:async()=>({matches:[],doubles:[],fixtures:[],rankings:{format:'unknown'}})}));await flush();
  check(invalid.html.includes('Ranking history could not be loaded'),'Nor is a file whose rankings cannot be read');
  asked.length=0;
  const viaProfile=render('player/p1',hostedCurves,'en',serve);await flush();
  viaProfile.context.location.hash='#curves/p1/p2/p4';viaProfile.handlers.hashchange();await flush();
  check(asked.join()==='records/c-p1.json,records/c-p2.json'&&lines(viaProfile.html)==='0:5 1:2'&&viaProfile.html.includes('<td colspan="3">No official ranking in the archive</td>'),'Coming from a profile, its file is used as it is; an athlete with no file has no ranking and no request');
  // The page as built, whatever this week's data are: athletes are taken from its own newest lists and
  // their histories from its own files. This runs in the unattended weekly refresh, so it asks no more
  // of the data than the page does: a row the page passes over is passed over here.
  const builtRows=built.rankings&&built.rankings.format==='ranking-snapshots-v1'?built.rankings.rows:[];
  const builtKnown=new Set(built.players.map(p=>p.id)),builtFiles=(built.meta.partitions||{}).player||{};
  const builtPick=[...new Set(builtRows.map(r=>r[1]))].filter(id=>builtKnown.has(id)&&builtFiles[id]&&fs.existsSync(path.join(root,'dist',builtFiles[id]))).slice(0,3);
  const builtAsked=[],fromDisk=async url=>{builtAsked.push(url);return {ok:true,json:async()=>JSON.parse(fs.readFileSync(path.join(root,'dist',url),'utf8'))};};
  const builtCurves=render('curves'+builtPick.map(id=>'/'+id).join(''),built,'en',fromDisk);await flush();
  check(builtAsked.join()===builtPick.map(id=>builtFiles[id]).join()&&chips(builtCurves.html)===builtPick.length&&!/undefined|NaN/.test(builtCurves.html)&&!builtCurves.html.includes('could not be loaded'),'The built page compares athletes of its own lists from their own files');
  const builtDates=new Set(),builtMost=[];
  for(const id of builtPick){
   const held=JSON.parse(fs.readFileSync(path.join(root,'dist',builtFiles[id]),'utf8')).rankings,onDate=new Map();
   const heldRows=Array.isArray(held)?held:held&&held.format==='ranking-snapshots-v1'?held.rows.map(r=>({date:held.snapshots[r[0]][0],player_id:r[1],points:r[3]})):[];
   for(const {date,player_id,points} of heldRows){
    if(player_id!==id||points===null||points===undefined||points===''||!Number.isFinite(Number(points))||!Number.isFinite(Date.parse(date+'T00:00:00Z')))continue;
    builtDates.add(date);
    if(!onDate.has(date))onDate.set(date,new Set());
    onDate.get(date).add(Number(points));
   }
   // Were two lists of one date ever to give an athlete different points, the page would show the
   // most senior list's: which one that is, is not this check's to decide, so it leaves that athlete out.
   if(onDate.size&&[...onDate.values()].every(values=>values.size===1))builtMost.push(Math.max(...[...onDate.values()].map(values=>[...values][0])));
  }
  const builtNumber=new Intl.NumberFormat('en-US',{maximumFractionDigits:1});
  check(builtDates.size?builtCurves.html.includes(`All values as a table · ${builtDates.size}<`)&&builtMost.every(v=>builtCurves.html.includes(`<strong>${builtNumber.format(v)}</strong>`)):!builtCurves.html.includes('rchart-body'),'The built comparison lists every date its files hold and each athlete\'s most points');
 }
 const hostedLeague=render('event/ttscore-777',hosted,'en',async()=>({ok:true,json:async()=>({...payload,standings:league.standings})}));await flush();
 check(hostedLeague.html.includes('Slot One')&&hostedLeague.html.includes('id="tab-standings"'),'Hosted league pages read standings from the event file');
 hostedLeague.context.location.hash='#player/p1';hostedLeague.handlers.hashchange();await flush();
 hostedLeague.context.location.hash='#event/ttscore-777';hostedLeague.handlers.hashchange();
 check(hostedLeague.html.includes('id="tab-standings"'),'Standings survive leaving and reopening the event');
 // League results grid: one per group of the source with three or more clubs, in the Team fixtures tab.
 // Rows are the home clubs in name order, columns the away clubs under the rows' numbers; a cell holds
 // every fixture of its pairing. Form is counted in whole fixture days. Nothing is totalled or ranked.
 {
  const fx=(id,home,away,hs,as,date,group=55,extra={})=>({id,event_id:'ttscore-777',home_club_id:home,away_club_id:away,status:'completed',date,home_score:hs,away_score:as,source_url:`https://app.ttscore.io/tournament_groups_league.php?group=${group}&customer=24`,...extra});
  const gridData=structuredClone(sample);
  gridData.clubs=[{id:'c1',name:'Test Club'},{id:'c2',name:'Other Club'},{id:'c3',name:'Alpha <b>'}];
  gridData.fixtures=[fx('f1','c1','c2',4,1,'2026-02-03'),fx('f2','c2','c1',4,2,'2026-02-10'),fx('f3','c3','c1',2,2,'2026-02-10'),
   fx('f4','c1','c3',4,0,'2026-02-17'),fx('f5','c1','c3',1,4,'2026-02-17'),fx('f6','c1','c3',4,3,'2026-01-20'),
   fx('f7','c2','c3',null,null,'2026-02-20',55,{status:'walkover'}),fx('f8','c3','c2',3,1,'',55,{source_url:'javascript:alert(1)?group=55'}),
   fx('f9','c1','',4,0,'2026-02-21'),fx('f10','c2','c2',4,0,'2026-02-22'),fx('g1','c1','c2',4,0,'2026-03-01',70)];
  gridData.standings=[row('55',1,4,'Test Club',{club_id:'c1'}),row('55',2,2,'Test Club',{club_id:'c1',team_name:'Test Club B'}),row('55',3,6,'Other Club',{club_id:'c2'}),row('55',4,0,'Alpha <b>',{club_id:'c3'})];
  const tabOf=(data,lang='en')=>{const page=render('event/ttscore-777',data,lang);page.click('tab-fixtures');return page.html;};
  const sectionsOf=html=>html.split('<section class="matrix-group">').slice(1).map(part=>part.slice(0,part.indexOf('</section>')));
  const cellsOf=section=>section.slice(section.indexOf('<tbody>'),section.indexOf('</tbody>')).split('<tr><th scope="row">').slice(1).map(r=>r.split('<td').slice(1));
  const formOf=section=>section.includes('matrix-form')?section.slice(section.indexOf('matrix-form')).split('<tr><th scope="row">').slice(1).map(r=>[...r.matchAll(/<b aria-hidden="true">([^<]*)<\/b>/g)].map(m=>m[1]).join(' | ')):[];
  const html=tabOf(gridData),parts=sectionsOf(html),grid=cellsOf(parts[0]||'');
  check(parts.length===1&&parts[0].includes('<h3>Results grid · Men</h3><span class="smallmuted">3 clubs · 9 fixtures</span>')&&parts[0].includes('role="region" aria-label="Results grid · Men"><table class="matrix"><caption class="sr-only">Each row is the home club'),'A group of three clubs gets a grid named after the source\'s table; a two-club group gets none');
  check(parts[0].includes('<th scope="col" class="matrix-corner">Home ↓ · Away →</th><th scope="col"><span aria-hidden="true" title="Alpha &lt;b&gt;">1</span><span class="sr-only">Alpha &lt;b&gt;</span></th><th scope="col"><span aria-hidden="true" title="Other Club">2</span><span class="sr-only">Other Club</span></th><th scope="col"><span aria-hidden="true" title="Test Club">3</span>')&&!html.includes('Alpha <b>'),'Columns carry the rows\' numbers for the eye and the escaped club names for screen readers');
  check(parts[0].split('<tr><th scope="row">').slice(1,4).map(r=>r.slice(0,r.indexOf('</th>'))).join('|')==='<span class="matrix-n" aria-hidden="true">1</span><a class="text-link" href="#club/c3">Alpha &lt;b&gt;</a>|<span class="matrix-n" aria-hidden="true">2</span><a class="text-link" href="#club/c2">Other Club</a>|<span class="matrix-n" aria-hidden="true">3</span><a class="text-link" href="#club/c1">Test Club</a><span class="smallmuted"> · 2 teams</span>','Rows are the clubs in name order, each a row header; a club the source lists twice says so');
  check(grid.length===3&&grid.every(r=>r.length===3)&&grid[2][1]==='><span class="matrix-fixture"><a class="matrix-score home" href="https://app.ttscore.io/tournament_groups_league.php?group=55&amp;customer=24" rel="noopener noreferrer" target="_blank" title="3 Feb 2026" aria-label="Test Club 4–1 Other Club · 3 Feb 2026 · Source">4–1</a></span></td>','A score sits in its home row and away column and links to the source\'s page for the group');
  check(grid[1][2].includes('aria-label="Other Club 4–2 Test Club · 10 Feb 2026 · Source">4–2</a>')&&grid[0][2].includes('<a class="matrix-score" href=')&&grid[0][2].includes('>2–2</a>'),'The return fixture has its own cell, and a draw is not tinted as a home win');
  check(grid[2][0].split('class="matrix-fixture"').length===4&&/>4–3<\/a><span class="smallmuted">20 Jan 2026<\/span>.*>4–0<\/a><span class="smallmuted">17 Feb 2026<\/span>.*<a class="matrix-score" [^>]*>1–4<\/a><span class="smallmuted">17 Feb 2026<\/span>/.test(grid[2][0]),'Several fixtures of one pairing share the cell, oldest day first, each with its date');
  check(grid[1][0].includes('>—–—</a><span class="smallmuted">Walkover</span>')&&!grid[1][0].includes('matrix-score home')&&grid[0][1]==='><span class="matrix-fixture"><span class="matrix-score home" title="—">3–1</span></span></td>'&&!html.includes('href="javascript'),'A fixture without a score shows its status, and an address that is not plain https is not linked');
  check(grid[0][0]===' class="matrix-self"></td>'&&grid[1][1].startsWith(' class="matrix-self"><span class="matrix-fixture">')&&grid[1][1].includes('>4–0</a>')&&html.split('class="matrix-fixture"').length-1===9&&!parts[0].includes('21 Feb 2026')&&html.includes('<h3>Team fixtures · 11</h3>')&&html.split('<td>21 Feb 2026</td>').length===2,'A fixture with one side unnamed is in no cell but stays in the full list under the grids');
  check(JSON.stringify(formOf(parts[0]))===JSON.stringify(['1W 1L | D | L','W | L','1W 1L | 1D 1L | W | W']),'Form is each club\'s fixture days in the group, newest first: one fixture shows its letter, several a count of each');
  check(parts[0].includes('<span class="matrix-day won" title="1 win"><span class="smallmuted">3 Feb 2026</span><b aria-hidden="true">W</b><span class="sr-only">1 win</span></span>')&&parts[0].includes('<span class="matrix-day" title="1 draw, 1 defeat"><span class="smallmuted">10 Feb 2026</span><b aria-hidden="true">1D 1L</b><span class="sr-only">1 draw, 1 defeat</span></span>')&&!/matrix-day won"[^>]*>(?:(?!<\/span><\/span>).)*[DL]<\/b>/.test(parts[0]),'A day is tinted only when every fixture was won, and its words say what the letters count');
  check(!parts[0].includes('20 Feb 2026</span><b')&&!parts[0].includes('22 Feb 2026</span><b')&&parts[0].includes('Test Club</a><span class="smallmuted"> · 2 teams</span></th><td><div class="matrix-days">'),'Form leaves out fixtures without a result or a date and a club against itself');
  check(parts[0].includes('A club with more than one team in the group has one row and one column')&&!html.includes('A cell with several scores')&&html.indexOf('Row: the club the source names first (home)')<html.indexOf('matrix-group')&&html.indexOf('Form: W won · D drawn · L lost')>html.indexOf('matrix-form'),'The notes say how to read the grid, that a club\'s teams share a row, and what form counts');
  const el=tabOf(gridData,'el'),elPart=sectionsOf(el)[0];
  check(elPart.includes('<h3>Πίνακας αποτελεσμάτων · Men</h3><span class="smallmuted">3 σωματεία · 9 συναντήσεις</span>')&&elPart.includes('Εντός ↓ · Εκτός →')&&elPart.includes(' · 2 ομάδες</span>')&&JSON.stringify(formOf(elPart))===JSON.stringify(['1Ν 1Η | Ι | Η','Ν | Η','1Ν 1Η | 1Ι 1Η | Ν | Ν'])&&elPart.includes('<span class="sr-only">1 ισοπαλία, 1 ήττα</span>')&&elPart.includes('aria-label="Test Club 4–1 Other Club · 3 Φεβ 2026 · Πηγή"')&&el.includes('Κενό κελί σημαίνει ότι το αρχείο δεν έχει τέτοια συνάντηση')&&el.includes('Φόρμα: Ν νίκη · Ι ισοπαλία · Η ήττα'),'Greek grid, form and notes');
  const cupOnly=structuredClone(gridData);cupOnly.fixtures=[gridData.fixtures[10],fx('g2','c2','c1',1,4,'2026-03-08',70),fx('g3','c1','c3',4,0,'2026-03-08',71)];
  const cupHtml=tabOf(cupOnly);
  check(!cupHtml.includes('matrix')&&!cupHtml.includes('<h3>Team fixtures')&&cupHtml.split('<td>8 Mar 2026</td>').length===3,'Ties of two clubs get no grid and the tab is the list it was');
  const plain=structuredClone(gridData);plain.standings=[];
  plain.fixtures=[...gridData.fixtures.slice(0,6),fx('h1','c1','c2',4,0,'2026-03-01',70),fx('h2','c2','c3',4,1,'2026-03-01',70),fx('h3','c3','c1',0,4,'2026-03-02',70)];
  const plainParts=sectionsOf(tabOf(plain));
  check(plainParts.length===2&&plainParts[0].includes('<h3>Results grid · 1/2</h3><span class="smallmuted">3 clubs · 6 fixtures</span>')&&plainParts[1].includes('<h3>Results grid · 2/2</h3>')&&plainParts[1].includes('aria-label="Results grid · 2/2"')&&plainParts[0].includes('A cell with several scores')&&!plainParts[1].includes('A cell with several scores')&&!plainParts[0].includes('teams</span>')&&!plainParts[0].includes('more than one team'),'Groups the source does not name are numbered on the page only, and a full cell is explained without guessing its cause');
  const loose=structuredClone(plain);loose.fixtures=plain.fixtures.slice(6).map(f=>({...f,source_url:'https://app.ttscore.io/league'}));
  const looseParts=sectionsOf(tabOf(loose));
  check(looseParts.length===1&&looseParts[0].includes('<h3>Results grid</h3>')&&cellsOf(looseParts[0])[2][1].includes('aria-label="Test Club 4–0 Other Club · 1 Mar 2026 · Source"'),'Fixtures whose address names no group form one grid');
  const longRun=structuredClone(plain);longRun.fixtures=Array.from({length:7},(_,i)=>fx('d'+i,'c1','c2',i%2?4:1,i%2?1:4,`2026-03-0${i+1}`)).concat(fx('d7','c3','c1',0,4,'2026-03-07'),fx('d8','c1','c3',4,0,'2026-03-07'));
  const runForm=formOf(sectionsOf(tabOf(longRun))[0]);
  check(runForm[2]==='2W 1L | W | L | W | L'&&runForm[1]==='W | L | W | L | W'&&runForm[0]==='2L','Form shows at most the five newest fixture days, and a day of three fixtures is one count');
  const undated=structuredClone(loose);undated.fixtures=loose.fixtures.map(f=>({...f,date:''}));
  const undatedHtml=tabOf(undated);
  check(sectionsOf(undatedHtml).length===1&&undatedHtml.split('class="matrix-fixture"').length===4&&!undatedHtml.includes('matrix-form')&&!undatedHtml.includes('Form: W won')&&undatedHtml.includes('aria-label="Test Club 4–0 Other Club · — · Source"'),'Fixtures without a date are in the grid, and a grid without dated results has no form table and no form note');
  check(!/<t[dh][^>]*>\s*(?:Pts|Points|Played|Position)/.test(html)&&parts[0].split('<table').length===3,'The grid adds no totals, points or positions of its own');
  // The hosted page as built: a competition's grid comes from its own result file. Whatever the
  // archive holds this week, the page must put every fixture it accepts in its home row and away
  // column and count each club's days as it says. The expectations below ask no more of the data
  // than the page does: a fixture without both clubs is passed over, and so is one without a result.
  const eventParts=built.meta.partitions.event,readPart=part=>JSON.parse(fs.readFileSync(path.join(root,'dist',part),'utf8'));
  const clubName=id=>(built.clubs.find(c=>c.id===id)||{name:id}).name,escHtml=v=>String(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const groupsIn=fixtures=>{const lists=new Map();for(const f of fixtures){if(!f.home_club_id||!f.away_club_id)continue;const g=(String(f.source_url||'').match(/[?&]group=(\d+)/)||[])[1]||'';lists.set(g,[...(lists.get(g)||[]),f]);}
   return [...lists.values()].map(list=>({list,clubs:[...new Set(list.flatMap(f=>[f.home_club_id,f.away_club_id]))].sort((a,b)=>String(clubName(a)).localeCompare(String(clubName(b)),'el')||String(a).localeCompare(String(b)))})).filter(g=>g.clubs.length>=3);};
  // As on the page, a competition's fixtures are those of its file that name it.
  const eventIds=Object.keys(eventParts).sort(),withGrid=[],own=(id,file)=>file.fixtures.filter(f=>f.event_id===id);
  for(const id of eventIds){if(withGrid.length===2)break;const file=readPart(eventParts[id]);if(groupsIn(own(id,file)).length)withGrid.push([id,file]);}
  for(const id of [...eventIds].reverse()){if(withGrid.some(([seen])=>seen===id))break;const file=readPart(eventParts[id]);if(groupsIn(own(id,file)).length){withGrid.push([id,file]);break;}}
  check(built.fixtures.length===0,'The hosted page as built holds no fixtures of its own');
  for(const [id,file] of withGrid){
   const page=render('event/'+id,built,'en',async url=>({ok:true,json:async()=>readPart(url)}));await flush();
   page.click('tab-fixtures');
   const want=groupsIn(own(id,file)),got=sectionsOf(page.html),rest=[...got];
   check(got.length===want.length&&page.html.split('class="matrix-fixture"').length-1===want.reduce((n,g)=>n+g.list.length,0)&&!/undefined|NaN/.test(got.join('')),`Built ${id}: one grid for each group of three or more clubs, holding each of its fixtures once`);
   for(const g of want){
    // The page orders its grids by the source's names; here each expected group finds its grid by its clubs.
    const heads=g.clubs.map((club,i)=>`<span class="matrix-n" aria-hidden="true">${i+1}</span>`+(built.clubs.some(c=>c.id===club)?`<a class="text-link" href="${escHtml('#club/'+encodeURIComponent(club))}">${escHtml(clubName(club))}</a>`:escHtml(clubName(club))));
    const at=rest.findIndex(part=>{const rows=part.slice(part.indexOf('<tbody>'),part.indexOf('</tbody>')).split('<tr><th scope="row">').slice(1);return rows.length===heads.length&&rows.every((r,i)=>r.startsWith(heads[i]));});
    check(at>=0,`Built ${id}: a grid has one row header for each club of the group, in name order`);
    if(at<0)continue;
    const part=rest.splice(at,1)[0],cells=cellsOf(part),placed=g.list.every(f=>{const cell=cells[g.clubs.indexOf(f.home_club_id)][g.clubs.indexOf(f.away_club_id)],same=g.list.filter(o=>o.home_club_id===f.home_club_id&&o.away_club_id===f.away_club_id);
     return cell.split('class="matrix-fixture"').length-1===same.length&&cell.includes(`>${escHtml(`${f.home_score??'—'}–${f.away_score??'—'}`)}</`);});
    check(cells.every(r=>r.length===g.clubs.length)&&placed,`Built ${id}: every score is in its home row and away column`);
    const days=club=>{const tally=new Map();for(const f of g.list){const home=f.home_club_id===club,away=f.away_club_id===club;if(home===away||f.status!=='completed'||!Number.isFinite(f.home_score)||!Number.isFinite(f.away_score)||!/^\d{4}-\d{2}-\d{2}$/.test(f.date||''))continue;
      const mine=home?f.home_score:f.away_score,theirs=home?f.away_score:f.home_score,day=tally.get(f.date)||[0,0,0];day[mine>theirs?0:mine<theirs?2:1]++;tally.set(f.date,day);}
     return [...tally].sort((a,b)=>b[0].localeCompare(a[0])).slice(0,5).map(([,day])=>day.map((n,i)=>n?(day[0]+day[1]+day[2]>1?n:'')+'WDL'[i]:'').filter(Boolean).join(' ')).join(' | ');};
    check(JSON.stringify(formOf(part))===JSON.stringify(g.clubs.map(days).filter(Boolean)),`Built ${id}: each club's form is its five newest fixture days in the group`);
   }
  }
 }
 const hostedInsight=structuredClone(insight);hostedInsight.matches=[];delete hostedInsight.match_ranks;
 hostedInsight.meta={...hostedInsight.meta,partitions:{player:{p1:'records/p1i.json'},event:{},club:{}}};
 const hostedBreakdown=render('player/p1',hostedInsight,'en',async()=>({ok:true,json:async()=>({matches:insight.matches,doubles:[],fixtures:[],match_ranks:insight.match_ranks})}));await flush();
 check(hostedBreakdown.html.includes('Best wins')&&hostedBreakdown.html.includes('<strong>#2</strong>'),'Hosted profiles read match positions from the player file');
 // The journey panel on a profile (journeyPanel in src/app.js): the earliest records, the ranking
 // categories, the clubs of the match sheets by season, and milestones dated by their match day.
 {
  const journeyPart=html=>{const at=html.indexOf('<section class="white-panel journey-panel"');return at<0?'':html.slice(at,html.indexOf('</section>',at)+10)};
  const plain=s=>s.replace(/<[^>]+>/g,'');
  // Each row as "label | small text under it | value", without its markup.
  const journeyRows=part=>[...part.matchAll(/<div class="stat-row"><span>(.*?)(?:<span class="smallmuted journey-under">(.*?)<\/span>)?<\/span><span>(.*?)<\/span><\/div>/g)].map(m=>[m[1],m[2]||'',m[3]].map(plain).join(' | '));
  const titles=part=>[...part.matchAll(/<h4>(.*?)<\/h4>/g)].map(m=>m[1]).join('|');
  const single=(id,date,event,won,club,extra={})=>({id,event_id:event,date,player1_id:'p1',player2_id:'p2',winner_id:won?'p1':'p2',club1_id:club,club2_id:'c2',score1:won?3:0,score2:won?0:3,status:'completed',source_url:'https://app.ttscore.io/test',...extra});
  const travelled=structuredClone(sample);
  travelled.clubs.push({id:'c3',name:'Third "<b>" Club'},{id:'c4',name:'Past List Club'});
  travelled.events.push({id:'j23',name:'Old "<b>" Open',season:'2023-24'},{id:'j24',name:'Mid Open',season:'2024-25'},{id:'j25',name:'New Open',season:'2025-26'},{id:'jbad',name:'Season unknown',season:'2025'});
  travelled.matches=[single('a1','2023-10-01','j23',true,'c1'),single('a2','2023-10-02','j23',false,'c1'),
   {...single('a3','2024-11-05','j24',true,'c2'),player1_id:'p2',player2_id:'p1',winner_id:'p1',club1_id:'c2',club2_id:'c1'},
   single('a4','2025-10-10','j25',true,'c3'),single('a5','2025-10-10','j25',true,'c3'),single('a6','2025-10-11','j25',false,'c3'),single('a7','2025-12-01','j25',true,'c1'),
   single('a8','2025-12-02','j25',true,'unknown-club'),single('a9','2025-09-01','jbad',true,'c4'),single('a10','2025-12-03','j25',true,'c4',{status:'walkover'})];
  travelled.doubles=[{id:'jd1',event_id:'j24',date:'2024-11-06',side1_name:'A / B',side2_name:'C / D',winner_side:'1',score1:3,score2:0,games:[[11,5],[11,5],[11,5]],status:'completed',player1_id:'p2',partner1_id:'p1',player2_id:'',partner2_id:'',identity_status:'resolved_members',source_url:'https://app.ttscore.io/test'}];
  const listed=(id,category,date,club,player='p1')=>({id,player_id:player,category,date,rank:5,points:90,club_id:club,source_url:'https://app.ttscore.io/test'});
  travelled.rankings=[listed('jr1','Άνδρες','2026-02-03','c2'),listed('jr2','Άνδρες','2026-01-03','c4'),listed('jr3','Έφηβοι','2026-01-03','c2')];
  const page=render('player/p1',travelled,'en'),part=journeyPart(page.html);
  check(titles(part)==='Earliest records in the archive|Categories on the ranking lists|Listed with'&&part.includes('<h3>Journey in the archive</h3>'),'The journey has a block for the earliest records, the categories and the clubs, and none for milestones that were not reached');
  check(page.html.indexOf('journey-panel')>page.html.indexOf('rchart-panel')&&page.html.indexOf('journey-panel')<page.html.indexOf('seg seg-wide'),'The journey sits under the ranking history, above the choice of competitions');
  const rows=journeyRows(part);
  check(rows.slice(0,3).join('\n')==="First ranking list | the archive&#39;s earliest list | 3 Jan 2026\nFirst singles match |  | 1 Oct 2023\nFirst doubles match |  | 6 Nov 2024",'The earliest ranking list, singles match and doubles match the archive holds are each named by kind');
  check(part.includes('<a class="text-link" href="#event/j23" title="Old &quot;&lt;b&gt;&quot; Open" aria-label="1 Oct 2023 · Old &quot;&lt;b&gt;&quot; Open">1 Oct 2023</a>'),'A day with one competition links to it, with the name escaped');
  check(rows.slice(3,5).join('\n')==='Άνδρες | 3 Jan 2026 – 3 Feb 2026 | 2 lists\nΈφηβοι | 3 Jan 2026 | 1 list','Each ranking category is shown as the source names it, senior first, with its lists and their dates');
  check(rows.slice(5).join('\n')==='Test Club | match sheets · 3 match days | 2023-24 – 2024-25\nThird &quot;&lt;b&gt;&quot; Club | match sheets · 2 match days | 2025-26\nTest Club | match sheets · 1 match day | 2025-26\nOther Club | newest ranking list | 3 Feb 2026','Clubs come from the match sheets: seasons in a row with the same clubs are one line, a season with two clubs lists both, and the newest ranking list adds its own');
  check(!part.includes('Past List Club')&&!part.includes('unknown-club')&&!part.includes('Season unknown'),'A past ranking list dates no club, and a sheet with an unknown club or season is left out');
  check(part.includes('href="#club/c3"')&&!/transfer|moved|joined|left /i.test(part)&&!/defeat|losing|lost|loss/i.test(part)&&!/\bage\b|years old|born/i.test(part),'Clubs are links and "listed with": the panel speaks of no transfer, no defeat and no age');
  page.click('scope-team');
  check(journeyPart(page.html)===part&&page.html.includes('id="scope-team" class="seg-btn active"'),'The journey counts the whole archive, whatever kind of competition is selected');
  const older=structuredClone(travelled);older.rankings.push(listed('jr4','Άνδρες','2025-06-01','c2','p2'));
  check(journeyRows(journeyPart(render('player/p1',older,'en').html))[0]==='First ranking list |  | 3 Jan 2026','A first list is marked as the archive\'s earliest only when it is');
  const gapped=structuredClone(travelled);gapped.rankings=[];gapped.matches=[single('g1','2023-10-01','j23',true,'c1'),single('g2','2025-10-10','j25',true,'c1')];
  check(journeyRows(journeyPart(render('player/p1',gapped,'en').html)).slice(-2).join('\n')==='Test Club | match sheets · 1 match day | 2023-24\nTest Club | match sheets · 1 match day | 2025-26','A season without a sheet ends a line: the same club before and after it is two lines, not one span');
  const split=structuredClone(travelled);split.rankings[2].club_id='c1';
  check(!journeyRows(journeyPart(render('player/p1',split,'en').html)).some(r=>r.includes('newest ranking list')),'When the newest lists disagree on the club, none is named');
  // Milestones: nine days of seven matches, six of them won. The 50th match falls on the eighth day
  // and the 50th win on the ninth, whichever order the day's matches come in.
  const marked=structuredClone(travelled);marked.doubles=[];marked.rankings=[];
  marked.matches=Array.from({length:9},(_,d)=>Array.from({length:7},(_,i)=>single(`k${d}-${i}`,`2026-03-0${d+1}`,d===7&&i>3?'j24':'j25',i>0,'c1'))).flat();
  marked.matches.push(single('kw','2026-03-07','j25',true,'c1',{status:'walkover'}));
  const markPart=journeyPart(render('player/p1',marked,'en').html),markRows=journeyRows(markPart);
  check(titles(markPart).endsWith('|Milestones in the archive')&&markRows.slice(-2).join('\n')==='50th singles match |  | 8 Mar 2026\n50th singles win |  | 9 Mar 2026','A milestone is the match day on which the count of matches or of wins reached the number; a walkover is not counted');
  check(markPart.includes('<span>8 Mar 2026</span>')&&markPart.includes('title="New Open" aria-label="9 Mar 2026 · New Open">9 Mar 2026</a>')&&markPart.includes('A milestone is dated by its match day'),'A milestone day links to its competition only when it has one, and the panel says why it names days');
  const shuffledMarks=structuredClone(marked);shuffledMarks.matches.reverse();
  check(journeyPart(render('player/p1',shuffledMarks,'en').html)===markPart,'The order of the matches in the data, or within a day, changes nothing in the journey');
  const undated=structuredClone(marked);undated.matches.push(single('ku','','j25',true,'c1'));
  const undatedRows=journeyRows(journeyPart(render('player/p1',undated,'en').html));
  const unwon=structuredClone(marked);unwon.matches.push(single('kn','2026-03-09','j25',true,'c1',{winner_id:'p9'}));
  check(undatedRows.join('\n')==='Test Club | match sheets · 9 match days | 2024-25 – 2025-26'&&journeyRows(journeyPart(render('player/p1',unwon,'en').html)).join('\n')===undatedRows.join('\n'),'A completed match without a day, or without a winner among its two players, leaves the counts open: no first match and no milestone is named, and the dated sheets still show the club');
  const greek=journeyPart(render('player/p1',marked,'el').html),greekFull=journeyPart(render('player/p1',travelled,'el').html);
  check(greekFull.includes('<h3>Διαδρομή στο αρχείο</h3>')&&greekFull.includes('<h4>Καταγράφεται με</h4>')&&greekFull.includes('φύλλα αγώνα · 3 αγωνιστικές ημέρες')&&greekFull.includes('η παλαιότερη λίστα του αρχείου')&&greek.includes('50ός αγώνας απλού')&&greek.includes('50ή νίκη στο απλό')&&!/μεταγραφ|ήττ|ηλικ/.test(greek+greekFull),'The journey is in Greek too, with the same care in its wording');
  const listsOnly=journeyPart(render('player/p1',rankingsOnly,'en').html);
  check(titles(listsOnly)==='Earliest records in the archive|Categories on the ranking lists'&&journeyRows(listsOnly).join('\n')==="First ranking list | the archive&#39;s earliest list | 3 Jan 2026\nMen | 3 Jan 2026 – 3 Feb 2026 | 2 lists",'An athlete with ranking lists and no results still has a journey, of lists only');
  check(journeyPart(render('player/p2',rankingsOnly,'en').html)===''&&render('player/p2',rankingsOnly,'en').html.includes('</main>'),'An athlete the archive holds nothing dated for has no journey panel');
  // The hosted page reads the same journey from the athlete's own file.
  const hostedJourney=structuredClone(travelled);hostedJourney.matches=[];hostedJourney.doubles=[];hostedJourney.rankings=[travelled.rankings[0],travelled.rankings[2]];
  hostedJourney.meta={...hostedJourney.meta,ranking_dates:{'Άνδρες':['2026-02-03','2026-01-03'],'Έφηβοι':['2026-01-03']},partitions:{player:{p1:'records/pj.json'},event:{},club:{}}};
  const asked=[],hostedPage=render('player/p1',hostedJourney,'en',async url=>{asked.push(url);return {ok:true,json:async()=>({matches:travelled.matches,doubles:travelled.doubles,fixtures:[],rankings:travelled.rankings})};});await flush();
  check(journeyPart(hostedPage.html)===part&&asked.join()==='records/pj.json','The hosted profile shows the same journey from the one file the profile already loads');
  // The built page's own files, whatever this week's data are. These checks run in the unattended
  // weekly refresh, so they ask no more of the data than the page does: the journey of a few
  // athletes is recomputed from their files and must be what the page shows, milestones or none.
  const builtFiles=built.meta.partitions.player||{},totals=built.meta.player_summary||{},knownPlayers=new Set(built.players.map(p=>p.id));
  const byPlayed=Object.keys(builtFiles).filter(id=>knownPlayers.has(id)&&/^[\w-]+$/.test(id)).sort((a,b)=>(totals[b]||[0])[0]-(totals[a]||[0])[0]||a.localeCompare(b));
  const chosen=[...new Set([byPlayed[0],byPlayed[1],byPlayed[Math.floor(byPlayed.length/2)],byPlayed[byPlayed.length-1]].filter(Boolean))];
  const day=/^\d{4}-\d{2}-\d{2}$/,marks=[50,100,250,500,750,1000,1500,2000],shownDay=d=>new Intl.DateTimeFormat('en-GB',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}).format(new Date(d+'T12:00:00Z'));
  const escaped=v=>String(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  for(const id of chosen){
   const file=JSON.parse(fs.readFileSync(path.join(root,'dist',builtFiles[id]),'utf8')),r=file.rankings;
   const lists=Array.isArray(r)?r.map(x=>[x.date,x.category]):r&&r.format==='ranking-snapshots-v1'?r.rows.map(([s])=>[r.snapshots[s][0],r.snapshots[s][1]]):[];
   const perCategory=new Map();for(const [date,category] of lists)if(category&&day.test(date||''))perCategory.set(category,(perCategory.get(category)||new Set()).add(date));
   const fit=file.matches.filter(m=>m.status==='completed'&&[m.player1_id,m.player2_id].includes(id));
   const allDated=fit.every(m=>day.test(m.date||'')&&[m.player1_id,m.player2_id].includes(m.winner_id)),wins=fit.filter(m=>m.winner_id===id).length;
   const expectedMarks=allDated?marks.filter(n=>n<=fit.length).length+marks.filter(n=>n<=wins).length:0;
   const builtPage=render('player/'+id,built,'en',async url=>url===builtFiles[id]?{ok:true,json:async()=>file}:{ok:false});await flush();
   const builtJourney=journeyPart(builtPage.html),builtRows=journeyRows(builtJourney);
   check(builtPage.html.includes('</main>')&&!builtPage.html.includes('Loading results')&&!/undefined|NaN|Invalid Date/.test(builtJourney)&&(builtJourney!==''||(!perCategory.size&&!(allDated&&fit.length))),'The built profile of '+id+' renders, with a journey when its file holds lists or results that can be counted');
   check([...perCategory].every(([category,dates])=>builtRows.some(row=>row.startsWith(escaped(category)+' | ')&&row.endsWith(` | ${dates.size} ${dates.size===1?'list':'lists'}`))),'The built journey of '+id+' names every ranking category of the file with its number of lists');
   check(builtRows.filter(row=>/^\d+th singles (match|win) \| /.test(row)).length===expectedMarks&&builtRows.some(row=>row.startsWith('First singles match | '))===(allDated&&fit.length>0)&&(!allDated||!fit.length||builtRows.includes('First singles match |  | '+shownDay(fit.reduce((a,m)=>m.date<a?m.date:a,fit[0].date)))),'The built journey of '+id+' names the first singles day and the milestones its file\'s own counts reach, or none');
  }
 }
 const hostedClub=structuredClone(clubData);hostedClub.fixtures=[];hostedClub.standings=[];delete hostedClub.club_players;
 hostedClub.meta={...hostedClub.meta,partitions:{player:{},event:{},club:{c1:'records/c1x.json'}}};
 const hostedClubPage=render('club/c1',hostedClub,'en',async()=>({ok:true,json:async()=>({matches:[],doubles:[],fixtures:clubData.fixtures,standings:clubData.standings,club_players:{c1:clubData.club_players.c1}})}));await flush();
 check(hostedClubPage.html.includes('<strong>2=</strong>')&&hostedClubPage.html.includes('Players in team matches · 2'),'Hosted club pages read positions and team counts from the club file');
 {
  // Doubles partners on a profile: each pair's matches together and its wins–defeats, counted from
  // the doubles whose four members are all identified, the pair with the most matches first.
  const pairsPart=html=>{const at=html.indexOf('<section class="white-panel pairs-panel">');return at<0?'':html.slice(at,html.indexOf('</section>',at)+10)};
  const pairRows=part=>[...part.matchAll(/<div class="stat-row"><span><a class="text-link" href="#player\/([^"]*)">([^<]*)<\/a><\/span><span><span class="smallmuted">(\d+) ([^<]*)<\/span> · <b>(\d+)–(\d+)<\/b><\/span><\/div>/g)].map(m=>({id:m[1],name:m[2],text:`${m[1]} ${m[3]} ${m[4]} ${m[5]}–${m[6]}`}));
  const listed=part=>pairRows(part).map(r=>r.text).join('|');
  const pairsData=structuredClone(scoped);
  pairsData.players.push({id:'q3',name:'Γάμμα Συμπαίκτης'},{id:'q4',name:'Zeta Partner'},{id:'q5',name:'Beta <b> Partner'});
  const pair=(id,first,second,winner_side,extra={})=>({id,event_id:'ttscore-777',date:'2026-02-03',side1_name:first.join(' / '),side2_name:second.join(' / '),winner_side,status:'completed',score1:3,score2:1,games:[],source_url:'https://app.ttscore.io/test',identity_status:'resolved_members',player1_id:first[0],partner1_id:first[1],player2_id:second[0],partner2_id:second[1],...extra});
  pairsData.doubles=[pair('d1',['p1','q3'],['p2','q4'],'1'),pair('d2',['p1','q3'],['p2','q4'],'2'),pair('d3',['q4','q5'],['q3','p1'],'2'),
   pair('d4',['p1','q4'],['q3','q5'],1,{event_id:'ttscore-5'}),pair('d5',['q5','p1'],['p2','q3'],'2'),
   // None of these may count: pair labels only, a member missing, not completed, no winning side,
   // a member named twice, a partner the page does not know, and a match the athlete did not play.
   pair('x1',['',''],['',''],'1',{identity_status:'source_pair_labels_only'}),pair('x2',['p1','q4'],['p2',''],'1'),pair('x3',['p1','q4'],['p2','q5'],'1',{status:'walkover'}),
   pair('x4',['p1','q4'],['p2','q5'],''),pair('x5',['p1','q4'],['p2','q4'],'1'),pair('x6',['p1','ghost'],['p2','q5'],'1'),pair('x7',['q3','q4'],['p2','q5'],'1')];
  const pairsView=render('player/p1',pairsData,'en'),pairsEn=pairsPart(pairsView.html);
  check(listed(pairsEn)==='q3 3 matches 2–1|q5 1 match 0–1|q4 1 match 1–0','The partners panel lists each pair with its matches together and its wins–defeats, most matches first and then by name, never by the result');
  check(pairsEn.includes('<h3>Doubles partners</h3>')&&pairsEn.includes('<a class="text-link" href="#player/q5">Beta &lt;b&gt; Partner</a>')&&!pairsEn.includes('<b> Partner')&&!pairsEn.includes('ghost'),'Each partner is a link to their profile, with the name escaped');
  check(pairsEn.includes('Identified pairs only: a doubles match is counted when all four athletes are identified')&&pairsEn.includes('in the archive')&&!/%|undefined|NaN/.test(pairsEn),'The panel says it covers identified pairs only, and shows no rate');
  check(pairsView.html.indexOf('pairs-panel')>pairsView.html.indexOf('Most-played opponents')&&pairsView.html.indexOf('pairs-panel')<pairsView.html.indexOf('<h3>By season</h3>'),'The partners panel closes the match breakdown');
  const pairsShuffled=structuredClone(pairsData);pairsShuffled.doubles.reverse();
  check(pairsPart(render('player/p1',pairsShuffled,'en').html)===pairsEn,'The order of the doubles in the data changes nothing');
  // From the other side of the table, x6 and x7 are matches of an identified pair (p2 with q5).
  check(listed(pairsPart(render('player/p2',pairsData,'en').html))==='q5 2 matches 0–2|q4 2 matches 1–1|q3 1 match 1–0','A pair is counted from either side of the table, and pairs level on matches stay in name order whatever their results');
  pairsView.click('scope-team');
  check(listed(pairsPart(pairsView.html))==='q3 3 matches 2–1|q5 1 match 0–1','The partners panel follows the competition type filter: team competitions');
  pairsView.click('scope-individual');
  check(listed(pairsPart(pairsView.html))==='q4 1 match 1–0','The partners panel follows the competition type filter: individual tournaments');
  const pairsEl=pairsPart(render('player/p1',pairsData,'el').html);
  check(pairsEl.includes('<h3>Συμπαίκτες στο διπλό</h3>')&&pairsEl.includes('<span class="smallmuted">3 αγώνες</span> · <b>2–1</b>')&&pairsEl.includes('<span class="smallmuted">1 αγώνας</span> · <b>0–1</b>')&&pairsEl.includes('Μόνο ταυτοποιημένα ζευγάρια')&&pairsEl.includes('στο αρχείο'),'The partners panel is shown in Greek');
  const unpaired=structuredClone(pairsData);unpaired.doubles=unpaired.doubles.filter(m=>m.id.startsWith('x'));
  check(!render('player/p1',unpaired,'en').html.includes('pairs-panel')&&!render('player/p1',scoped,'en').html.includes('pairs-panel'),'Without an identified pair there is no partners panel');
  const partnerOnly=render('player/q3',pairsData,'en').html;
  check(!partnerOnly.includes('pairs-panel')&&!partnerOnly.includes('Match breakdown')&&partnerOnly.includes('Pair members identified'),'The panel is part of the match breakdown: a profile without completed singles has neither, and still lists its doubles');
  // Hosted: the athlete's own file already carries their doubles, so the panel needs no other request.
  const pairsHosted=structuredClone(pairsData);pairsHosted.matches=[];pairsHosted.doubles=[];pairsHosted.fixtures=[];
  pairsHosted.meta={...pairsHosted.meta,partitions:{player:{p1:'records/p1d.json'},event:{},club:{}}};
  const pairsFile={matches:pairsData.matches,doubles:pairsData.doubles.filter(m=>[m.player1_id,m.partner1_id,m.player2_id,m.partner2_id].includes('p1')),fixtures:[]},asked=[];
  const pairsLoaded=render('player/p1',pairsHosted,'en',async url=>{asked.push(url);return {ok:true,json:async()=>pairsFile};});
  check(pairsLoaded.html.includes('Loading results')&&!pairsLoaded.html.includes('pairs-panel'),'A hosted profile shows no partners before its file arrives');
  await flush();
  check(pairsPart(pairsLoaded.html)===pairsEn&&asked.join()==='records/p1d.json','A hosted profile counts its partners from the athlete\'s own file, with no other request');
  // The built page's own files, whatever this week's data are. These checks run in the unattended
  // weekly refresh, so they ask no more of the data than the page does: the expected pairs are
  // counted here from the athlete's file by the page's own rule, and an archive without an
  // identified pair is no failure.
  const builtFiles=built.meta.partitions.player,builtNames=new Map(built.players.map(p=>[p.id,String(p.name||'')]));
  const escaped=v=>v.replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const fromDist=async url=>/^records\/[\w.-]+$/.test(url)?{ok:true,json:async()=>JSON.parse(fs.readFileSync(path.join(root,'dist',url),'utf8'))}:{ok:false};
  const builtPairs=(id,file)=>{
   const tally=new Map();
   for(const m of file.doubles){
    const sides=[[m.player1_id,m.partner1_id],[m.player2_id,m.partner2_id]],all=sides.flat(),side=sides.findIndex(s=>s.includes(id)),won=String(m.winner_side);
    if(m.status!=='completed'||side<0||!['1','2'].includes(won)||!all.every(v=>typeof v==='string'&&v)||new Set(all).size!==4)continue;
    const other=sides[side].find(v=>v!==id);if(!builtNames.has(other))continue;
    const row=tally.get(other)||{id:other,name:builtNames.get(other),played:0,won:0};row.played++;if(won===String(side+1))row.won++;tally.set(other,row);
   }
   return [...tally.values()].sort((a,b)=>b.played-a.played||a.name.localeCompare(b.name,'el')||a.id.localeCompare(b.id));
  };
  let withPairs=0,withoutPairs=0,scanned=0;
  for(const id of Object.keys(builtFiles).sort()){
   if(withPairs>=3||scanned>=400)break;
   if(!builtNames.has(id))continue;
   scanned++;
   const file=JSON.parse(fs.readFileSync(path.join(root,'dist',builtFiles[id]),'utf8')),pairs=builtPairs(id,file);
   // The breakdown, and so the panel, is shown for an athlete with a completed single.
   if(!file.matches.some(m=>m.status==='completed')||(pairs.length?withPairs>=3:withoutPairs>=1))continue;
   const view=render('player/'+id,built,'en',fromDist);await flush();
   const rows=pairRows(pairsPart(view.html));
   if(pairs.length){
    withPairs++;
    check(rows.map(r=>r.text).join('|')===pairs.map(p=>`${encodeURIComponent(p.id)} ${p.played} ${p.played===1?'match':'matches'} ${p.won}–${p.played-p.won}`).join('|')&&rows.every((r,i)=>r.name===escaped(pairs[i].name)),'The built profile of '+id+' lists the partners its own file holds, with each pair\'s record');
   }else{
    withoutPairs++;
    check(view.html.includes('Match breakdown')&&!view.html.includes('pairs-panel'),'The built profile of '+id+' has no identified pair and shows no partners panel');
   }
  }
  check(built.doubles.length===0,'The hosted page as built holds no doubles: they come with each athlete\'s file');
 }
 hosted.meta.release_id='old-release';let interval=0;
 const updated=render('home',hosted,'en',async url=>({ok:true,json:async()=>({release_id:'new-release'})}),
  {setInterval(fn,delay){interval=delay;}});
 await flush();
 check(interval===300000&&updated.html.includes('An updated archive is available.')&&updated.html.includes('Load update'),'Hosted pages announce later releases without automatic navigation');
 hosted.meta.version='1.4.2';
 const newer=render('home',hosted,'en',async url=>({ok:true,json:async()=>({release_id:'new-release',version:'1.5.0'})}),{setInterval(){}});
 await flush();
 check(newer.html.includes('Version 1.5.0 of the archive is available.')&&newer.html.includes('>v1.4.2 ↗</a>'),'The update notice names the newer release while the footer keeps the loaded one');
 const rebuilt=render('home',hosted,'el',async url=>({ok:true,json:async()=>({release_id:'new-release',version:'1.4.2'})}),{setInterval(){}});
 await flush();
 check(rebuilt.html.includes('Υπάρχουν νεότερα δεδομένα στο αρχείο.')&&!rebuilt.html.includes('Η έκδοση'),'A rebuilt copy of the same release is announced without a version number');
 const rankHosted=structuredClone(sample);
 rankHosted.rankings=[sample.rankings[0]];rankHosted.matches=[];rankHosted.fixtures=[];
 rankHosted.meta={...rankHosted.meta,ranking_dates:{Men:['2026-02-03','2026-01-03']},table_counts:{rankings:2},
  partitions:{player:{p1:'records/p1r.json'},ranking:{'2026-01-03':'records/r0103.json'},event:{},club:{}}};
 const rankFiles={'records/p1r.json':{matches:sample.matches,doubles:[],fixtures:[],rankings:sample.rankings},
  'records/r0103.json':{matches:[],doubles:[],fixtures:[],rankings:[sample.rankings[1]]}};
 const fetchRankFile=async url=>({ok:true,json:async()=>rankFiles[url]});
 const hostedProfile=render('player/p1',rankHosted,'en',fetchRankFile);await flush();
 check((hostedProfile.html.match(/class="pt"/g)||[]).length===2,'Hosted profile charts the full history from the player file');
 {
  const movedHosted=structuredClone(rankHosted);movedHosted.players[0].club_as_of='2026-01-03';movedHosted.rankings=[{...sample.rankings[0],club_id:'c2'}];
  const asked=[],keep=async url=>{asked.push(url);return fetchRankFile(url)};
  const movedProfile=render('player/p1',movedHosted,'en',keep);await flush();
  check(movedProfile.html.includes('<span>♧ Other Club · ranking list of 3 Feb 2026</span>')&&asked.join()==='records/p1r.json','A hosted profile takes the club from the newest list the page already holds, and asks only for the athlete\'s own file');
  const stripAsked=[],stripHome=render('home',movedHosted,'en',async url=>{stripAsked.push(url);return {ok:false}},{localStorage:{getItem:key=>key==='tt_lang'?'en':key==='tt_follow'?'{"players":["p1"],"clubs":[]}':null,setItem(){}}});await flush();
  check(followPart(stripHome.html).includes('Other Club')&&!stripAsked.some(url=>String(url).startsWith('records/')),'The followed strip shows the same club and asks for no file');
 }
 const hostedRanks=render('rankings',rankHosted,'en',fetchRankFile);
 check(hostedRanks.html.includes('#15')&&!hostedRanks.html.includes('#20')&&hostedRanks.html.includes('value="2026-01-03"'),'Hosted rankings list every date but inline only the latest snapshot');
 check(hostedRanks.html.includes('<option value="latest">3 Feb 2026</option>')&&!hostedRanks.html.includes('value="2026-02-03"'),'Hosted rankings name the newest date in the picker and offer it once, so it never asks for a file');
 hostedRanks.change('ranking-date','2026-01-03');await flush();
 check(hostedRanks.html.includes('#20')&&!hostedRanks.html.includes('#15'),'A past ranking date loads its own snapshot file');
 check(hostedRanks.html.includes('<option value="latest">3 Feb 2026</option>')&&hostedRanks.html.includes('<option value="2026-01-03" selected>3 Jan 2026</option>')&&!hostedRanks.html.includes('<th scope="col">Date</th>'),'With a past list loaded the hosted picker still names the newest date first');
 const pack=rows=>({format:'ranking-snapshots-v1',snapshots:[...new Map(rows.map(r=>[r.date+'|'+r.category,[r.date,r.category,'s',r.source_url]])).values()],clubs:[''],
  rows:rows.map(r=>[[...new Map(rows.map(x=>[x.date+'|'+x.category,0])).keys()].indexOf(r.date+'|'+r.category),r.player_id,r.rank,r.points,0])});
 const packedHosted=structuredClone(rankHosted);packedHosted.rankings=pack([sample.rankings[0]]);
 const packedFiles={'records/p1r.json':{matches:sample.matches,doubles:[],fixtures:[],rankings:pack(sample.rankings)},
  'records/r0103.json':{matches:[],doubles:[],fixtures:[],rankings:pack([sample.rankings[1]])}};
 const fetchPacked=async url=>({ok:true,json:async()=>packedFiles[url]});
 const packedProfile=render('player/p1',packedHosted,'en',fetchPacked);await flush();
 check((packedProfile.html.match(/class="pt"/g)||[]).length===2&&packedProfile.html.includes('#15 Men'),'Compact ranking files decode into the profile chart');
 const packedMoves=structuredClone(packedHosted);packedMoves.rankings.rows[0].push(17);
 check(render('rankings',packedMoves,'en').html.includes('<span aria-hidden="true">▲2</span>'),'Compact ranking rows carry the previous position');
 const packedRanks=render('rankings',packedHosted,'en',fetchPacked);packedRanks.change('ranking-date','2026-01-03');await flush();
 check(packedRanks.html.includes('#20')&&!packedRanks.html.includes('#15'),'Compact past snapshot files decode on the Rankings page');
 const rosterHosted=render('players',rankHosted,'en',fetchRankFile);
 check(rosterHosted.html.includes('class="rank-num">15<')&&rosterHosted.html.includes('value="2026-01-03"'),'Hosted Athletes page lists the inline latest snapshot and offers every month');
 rosterHosted.change('roster-month','2026-01-03');await flush();
 check(rosterHosted.html.includes('class="rank-num">20<')&&!rosterHosted.html.includes('class="rank-num">15<'),'A past month on the Athletes page loads that date\'s snapshot file');
 check(rosterHosted.html.includes('class="source-note roster-note"'),'A past list loaded from its own file says what its clubs are');
 rosterHosted.click('roster-tab-1');
 check(rosterHosted.html.includes('class="rank-num">15<')&&!rosterHosted.html.includes('class="rank-num">20<'),'Choosing the tab again returns to the latest snapshot');
 // Feedback form: absent until the form service's key is set; with it, every page links to the form.
 const keyLine=/const FEEDBACK_KEY='[^']*';/;
 const noKey={source:script.replace(keyLine,"const FEEDBACK_KEY='';")},withKey={source:script.replace(keyLine,"const FEEDBACK_KEY='test-key';")};
 check(keyLine.test(script)&&withKey.source.includes("FEEDBACK_KEY='test-key'"),'The test can switch the feedback form on and off');
 check(!render('home',sample,'en',undefined,noKey).html.includes('#feedback')&&!render('about',sample,'en',undefined,noKey).html.includes('#feedback')&&render('feedback',sample,'en',undefined,noKey).html.includes('404'),'Without a form key there is no feedback link, panel or page');
 const sent=[];let answer=async()=>({ok:true,json:async()=>({success:true})});
 const post=(url,options)=>{sent.push({url,options});return answer();};
 const type=(view,id,value)=>view.handlers.input({target:{id,value,matches(sel){return sel.split(',').includes('#'+id)}}});
 const submit=view=>{let stopped=false;view.handlers.submit({target:{id:'feedback-form'},preventDefault(){stopped=true}});return stopped;};
 check(render('home',sample,'en',post,withKey).html.includes('<a class="text-link" href="#feedback">Feedback</a>')&&render('about',sample,'el',post,withKey).html.includes('Στείλτε σχόλια →'),'The footer and About link to the feedback form');
 const formPrivacy=render('about',sample,'en',post,withKey).html,formPrivacyEl=render('about',sample,'el',post,withKey).html,noFormPrivacy=render('about',sample,'en',undefined,noKey).html;
 check(['<strong>Feedback form.</strong> Using the form is optional.','your email address if you give one, the page you came from, the site version and the language','Web3Forms',"site owner's inbox",'receives your IP address','spam filters','up to three years','href="https://web3forms.com/privacy"'].every(v=>formPrivacy.includes(v)),'The privacy notice says what the feedback form sends, where it goes and what Web3Forms keeps');
 check(['<strong>Φόρμα σχολίων.</strong> Η χρήση της φόρμας είναι προαιρετική.','Web3Forms','διεύθυνση IP','έως τρία χρόνια','Πολιτική απορρήτου Web3Forms'].every(v=>formPrivacyEl.includes(v)),'The feedback paragraph of the privacy notice is available in Greek');
 check(noFormPrivacy.includes('Privacy and personal data')&&!noFormPrivacy.includes('Web3Forms')&&!noFormPrivacy.includes('Feedback form.'),'Without a form key the privacy notice keeps its other parts and does not mention the form');
 const form=render('player/p1',sample,'en',post,withKey);
 form.context.location.hash='#feedback';form.handlers.hashchange();
 check(form.context.document.title==='Feedback · Greek TT Archive'&&form.html.includes('id="feedback-form"')&&form.html.includes('<textarea class="control" id="fb-message"')&&form.html.includes('the page you came from (#player/p1)'),'The feedback page shows the form and says which page is sent along');
 check(submit(form)&&form.html.includes('Write a message before sending.')&&!sent.length,'An empty message is refused without a request');
 type(form,'fb-message','  Add <club> logos  ');type(form,'fb-email','not-an-address');submit(form);
 check(form.html.includes('The email address does not look right.')&&form.html.includes('Add &lt;club&gt; logos')&&!sent.length,'A malformed reply address is refused and the text is kept, escaped');
 form.click('lang-switch');
 check(form.html.includes('Το μήνυμά σας')&&form.html.includes('Add &lt;club&gt; logos')&&form.html.includes('value="not-an-address"'),'Switching language keeps what was typed');
 form.click('lang-switch');
 type(form,'fb-email','reader@example.org');form.change('fb-topic','broken');
 let release;answer=()=>new Promise(resolve=>{release=resolve});
 submit(form);
 check(form.html.includes('<button class="primary-btn" type="submit" disabled>Sending…</button>'),'The button is disabled while the message is on its way');
 submit(form);await flush();check(sent.length===1,'A second press while sending sends nothing more');
 const posted=JSON.parse(sent[0].options.body);
 check(sent[0].url==='https://api.web3forms.com/submit'&&sent[0].options.method==='POST'&&sent[0].options.headers['Content-Type']==='application/json','Feedback is posted as JSON to the form service');
 check(posted.access_key==='test-key'&&posted.message==='Add <club> logos'&&posted.email==='reader@example.org'&&posted.topic==='Something does not work'&&posted.subject==='Greek TT Archive feedback: Something does not work'&&posted.page==='#player/p1'&&posted.language==='en','The request carries the message, topic, reply address, page and language');
 release({ok:true,json:async()=>({success:true})});await flush();
 check(form.html.includes('Thank you, your message was sent.')&&form.html.includes('href="#player/p1"')&&!form.html.includes('id="feedback-form"'),'A sent message is confirmed with a way back to the page the visitor came from');
 form.click('fb-again');
 check(form.html.includes('id="feedback-form"')&&!form.html.includes('Add &lt;club&gt; logos')&&form.html.includes('value="reader@example.org"'),'Another message starts from an empty text');
 for(const [name,reply] of [['a refusal',async()=>({ok:false,json:async()=>({success:false})})],['a network failure',async()=>{throw new Error('offline')}],['an unreadable reply',async()=>({ok:true,json:async()=>{throw new Error('not JSON')}})]]){
  const failing=render('feedback',sample,'en',reply,withKey);type(failing,'fb-message','Still here');submit(failing);await flush();
  check(failing.html.includes('The message was not sent.')&&failing.html.includes('>Still here</textarea>')&&failing.html.includes('>Send feedback</button>'),'After '+name+' the form says so and keeps the text');
 }
 const direct=render('feedback',sample,'en',post,withKey);sent.length=0;answer=async()=>({ok:true,json:async()=>({success:true})});
 check(!direct.html.includes('the page you came from'),'A form opened directly names no previous page');
 type(direct,'fb-message','Hello');type(direct,'fb-website','https://spam.example');submit(direct);await flush();
 check(!sent.length&&direct.html.includes('Thank you, your message was sent.'),'A filled hidden field sends nothing');
 const leaving=render('feedback',sample,'en',post,withKey);type(leaving,'fb-message','Bye');submit(leaving);await flush();
 leaving.context.location.hash='#home';leaving.handlers.hashchange();leaving.context.location.hash='#feedback';leaving.handlers.hashchange();
 check(sent.length===1&&JSON.parse(sent[0].options.body).page==='(opened directly)'&&leaving.html.includes('id="feedback-form"'),'Coming back after a sent message shows an empty form again');
 // Visit counter: off until the GoatCounter site code is set; with it, only the published page
 // reports a visit, once per load, and never which page of the archive was opened.
 const codeLine=/const VISITS_CODE='[^']*';/;
 const uncounted={source:script.replace(codeLine,"const VISITS_CODE='';")},counted={source:script.replace(codeLine,"const VISITS_CODE='test-site';")};
 check(codeLine.test(script)&&counted.source.includes("VISITS_CODE='test-site'"),'The test can switch the visit counter on and off');
 const hits=[];
 function Pixel(){Object.defineProperty(this,'src',{set(url){hits.push(url)}});}
 // What a request tells the counter: its address after the host, without the random suffix
 // (which can spell anything by chance and is ignored by GoatCounter).
 const named=url=>url.split('/count')[1].replace(/&rnd=[a-z0-9]*$/,'');
 const live=(route='home')=>({hash:'#'+route,hostname:'thanospolimeridis.github.io'});
 const visit=({route='home',data=hosted,lang='en',source=counted.source,location=live(route),fetcher=async()=>({ok:false}),...extras}={})=>{hits.length=0;return render(route,data,lang,fetcher,{source,location,Image:Pixel,...extras});};
 visit({source:uncounted.source});
 check(!hits.length,'Without a site code the published page reports no visit');
 // Following must make no request and change none: the same visit with and without a list.
 const heard=[],overhear=async(...args)=>{heard.push(JSON.stringify(args));return {ok:false}},quiet=()=>new Promise(resolve=>setTimeout(resolve,0));
 visit({fetcher:overhear});await quiet();
 const plainRequests=JSON.stringify([hits.map(named),heard.splice(0)]);
 const followedVisit=visit({fetcher:overhear,localStorage:browserStore('en',{tt_follow:'{"players":["p1","p2"],"clubs":["c1"]}'})});await quiet();
 check(followedVisit.html.includes('class="digest following"')&&JSON.parse(plainRequests).flat().length>0&&JSON.stringify([hits.map(named),heard.splice(0)])===plainRequests,'Following makes no request of its own and adds nothing to the ones the page makes anyway');
 visit();
 check(hits.length===1&&/^https:\/\/test-site\.goatcounter\.com\/count\?p=\/&rnd=[a-z0-9]+$/.test(hits[0]),'With a site code the published page reports one visit, to the fixed path');
 const profile=visit({route:'player/p1'});await flush();
 profile.context.location.hash='#club/c1';profile.handlers.hashchange();await flush();
 check(hits.length===1&&hits[0].includes('?p=/&rnd=')&&!/player|club|p1|c1/.test(named(hits[0])),'An opened profile is not named to the counter, and moving through the site reports nothing more');
 visit({referrer:'https://www.example.org/links/table-tennis?q=private#part'});
 check(hits.length===1&&hits[0].includes('&r=https%3A%2F%2Fwww.example.org%2Flinks%2Ftable-tennis&rnd=')&&!named(hits[0]).includes('private')&&!named(hits[0]).includes('part'),'A referring page is passed on without its query or fragment');
 visit({referrer:'https://thanospolimeridis.github.io/greek-tt-stats/offline.html'});
 check(hits.length===1&&!hits[0].includes('&r='),'A page of the site itself is not passed on as the referring page');
 visit({referrer:'android-app://com.example.mail/'});
 check(hits.length===1&&!hits[0].includes('&r='),'Only a web address is passed on as the referring page');
 for(const [name,options] of [['a local preview',{location:{hash:'#home',hostname:'localhost'}}],['a copy opened from a file',{location:{hash:'#home',hostname:''}}],['another host',{location:{hash:'#home',hostname:'example.github.io'}}],
   ['the offline copy',{data:sample}],['a browser that sends Do Not Track',{navigator:{doNotTrack:'1'}}],['a browser that sends Global Privacy Control',{navigator:{globalPrivacyControl:true}}]]){
  visit(options);
  check(!hits.length,'No visit is reported from '+name);
 }
 visit({navigator:{doNotTrack:'0',globalPrivacyControl:false}});
 check(hits.length===1,'A browser that sends neither signal is counted');
 check(render('home',hosted,'en',async()=>({ok:false}),{source:counted.source,location:live()}).html.includes('</main>'),'A browser that cannot load an image still shows the page');
 const countedPrivacy=visit({route:'about'}).html,countedPrivacyEl=visit({route:'about',lang:'el'}).html;
 check(['<strong>Visit counting.</strong>','GoatCounter, a visitor-statistics service, once each time it is opened','does not say which competition, athlete or club','sets no cookies and stores nothing in your browser','receives your IP address','never written to disk','up to eight hours','Finland and Germany','GDPR Article 6(1)(f)','Do Not Track or Global Privacy Control','The site uses no cookies or advertising;','href="https://www.goatcounter.com/help/privacy"'].every(v=>countedPrivacy.includes(v))&&!countedPrivacy.includes('analytics'),'With the counter on, the privacy notice says what is sent, what GoatCounter keeps and how to stay uncounted, and no longer says there are no statistics');
 check(['<strong>Μέτρηση επισκέψεων.</strong>','GoatCounter','διεύθυνση IP','έως οκτώ ώρες','Φινλανδία και τη Γερμανία','Do Not Track ή Global Privacy Control','δεν χρησιμοποιεί cookies ή διαφημίσεις·','Πολιτική απορρήτου GoatCounter'].every(v=>countedPrivacyEl.includes(v))&&!countedPrivacyEl.includes('cookies, στατιστικά επισκεψιμότητας'),'The visit-counting paragraph of the privacy notice is available in Greek');
 const uncountedPrivacy=visit({route:'about',source:uncounted.source}).html,offlinePrivacy=visit({route:'about',data:sample}).html;
 check([uncountedPrivacy,offlinePrivacy].every(html=>html.includes('The site uses no cookies, analytics or advertising;')&&!html.includes('GoatCounter')&&!html.includes('Visit counting.'))&&visit({route:'about',lang:'el',source:uncounted.source}).html.includes('cookies, στατιστικά επισκεψιμότητας ή διαφημίσεις·'),'Without a site code, and in the offline copy, the privacy notice still says there are no visit statistics');
 // Visit count in the footer: read from GoatCounter by the same pages that report a visit, and
 // shown only when a usable number comes back.
 const sinceLine=/const VISITS_SINCE='[^']*';/;
 const dated={source:counted.source.replace(sinceLine,"const VISITS_SINCE='2026-12-05';")},undated={source:counted.source.replace(sinceLine,"const VISITS_SINCE='';")};
 check(sinceLine.test(script)&&undated.source.includes("VISITS_SINCE='';"),'The test can switch the footer visit count on and off');
 const asked=[];let total=async()=>({ok:true,json:async()=>({count:'12 345',count_unique:'12 345'})});
 const counter=url=>{asked.push(url);return total();};
 const tally=async(options={})=>{asked.length=0;const view=visit({source:dated.source,fetcher:counter,...options});await flush();return view;};
 const tallied=await tally();
 check(asked.length===1&&asked[0]==='https://test-site.goatcounter.com/counter/%2F.json'&&hits.length===1,'The published page reads the visit count once, next to reporting its own visit');
 check(/<div class="footer-code">Open-source · no subscriptions · [^]*?<span id="visit-total"> · <span class="footer-visits">12,345 visits since 5 Dec 2026<\/span><\/span><\/div>/.test(tallied.html),'The footer shows the number of visits and the day counting began');
 check((await tally({lang:'el'})).html.includes('<span id="visit-total"> · <span class="footer-visits">12.345 επισκέψεις από 5 Δεκ 2026</span></span></div>'),'The footer visit count is available in Greek');
 tallied.context.location.hash='#about';tallied.handlers.hashchange();await flush();
 check(asked.length===1&&tallied.html.includes('12,345 visits since'),'Moving through the site keeps the count without reading it again');
 for(const [text,shown] of [['1,234','1,234 visits'],['1.234','1,234 visits'],["1'234",'1,234 visits'],['1 234 567','1,234,567 visits'],['987','987 visits'],['1','1 visit since']]){
  total=async()=>({ok:true,json:async()=>({count:text})});
  check((await tally()).html.includes(`<span class="footer-visits">${shown}`),'A count written as '+JSON.stringify(text)+' is shown as '+shown);
 }
 total=async()=>({ok:true,json:async()=>({count:'1'})});
 check((await tally({lang:'el'})).html.includes('<span class="footer-visits">1 επίσκεψη από 5 Δεκ 2026</span>'),'A single visit is named in the singular in Greek');
 for(const [name,reply] of [['the counter is switched off at GoatCounter',async()=>({ok:false,status:403,json:async()=>({count:'99'})})],['the network fails',async()=>{throw new Error('offline')}],['the reply is not JSON',async()=>({ok:true,json:async()=>{throw new Error('not JSON')}})],
   ['the reply has no count',async()=>({ok:true,json:async()=>({})})],['the count is not a number',async()=>({ok:true,json:async()=>({count:'many'})})],['the count is abbreviated',async()=>({ok:true,json:async()=>({count:'1.2k'})})],['the count is zero',async()=>({ok:true,json:async()=>({count:'0'})})]]){
  total=reply;const view=await tally();
  check(asked.length===1&&view.html.includes('</footer>')&&!/visits? since/.test(view.html),'The footer shows no count when '+name);
 }
 total=async()=>({ok:true,json:async()=>({count:'12 345'})});
 for(const [name,options] of [['a local preview',{location:{hash:'#home',hostname:'localhost'}}],['the offline copy',{data:sample}],['a browser that sends Do Not Track',{navigator:{doNotTrack:'1'}}],['a browser that sends Global Privacy Control',{navigator:{globalPrivacyControl:true}}],
   ['a page without a site code',{source:uncounted.source}],['a page without a starting day',{source:undated.source}]]){
  const view=await tally(options);
  check(!asked.length&&!/visits? since/.test(view.html),'The visit count is not read from '+name);
 }
 let deliver;total=()=>new Promise(resolve=>{deliver=resolve});
 const late=await tally({route:'about'});
 check(late.html.includes('<span id="visit-total"></span></div>')&&!late.html.includes('visits since'),'Until the count arrives the footer keeps an empty place for it');
 late.html=late.html.replace('<main','<main data-in-use');
 deliver({ok:true,json:async()=>({count:'12 345'})});await flush();
 check(late.html.includes('<main data-in-use')&&late.html.includes('<span id="visit-total"> · <span class="footer-visits">12,345 visits since 5 Dec 2026</span></span></div>'),'A count that arrives late is written into the footer without redrawing the page');
 late.context.location.hash='#events';late.handlers.hashchange();
 check(!late.html.includes('data-in-use')&&late.html.includes('12,345 visits since 5 Dec 2026'),'Later pages draw the count with their footer');
 // A link straight to a profile or competition: its result file and the count load side by side.
 for(const [route,part,loaded] of [['player/p1',hosted.meta.partitions.player.p1,'class="title-detail">Γιώργος Παίκτης'],['event/ttscore-777',hosted.meta.partitions.event['ttscore-777'],'class="title-detail"']]){
  for(const countFirst of [true,false]){
   const wanted=[],answer={};
   const both=url=>{wanted.push(url);return new Promise(resolve=>{answer[url.includes('goatcounter.com')?'count':'results']=resolve});};
   const deep=visit({route,source:dated.source,fetcher:both});
   const steps=[['count',()=>answer.count({ok:true,json:async()=>({count:'12 345'})})],['results',()=>answer.results({ok:true,json:async()=>payload})]];
   if(!countFirst)steps.reverse();
   steps[0][1]();await flush();
   check(countFirst?deep.html.includes('Loading results')&&deep.html.includes('12,345 visits since'):deep.html.includes(loaded)&&!deep.html.includes('visits since'),`On ${route}, the ${steps[0][0]} arriving first leaves the other still loading`);
   steps[1][1]();await flush();
   check(wanted.length===2&&wanted.filter(url=>url===part).length===1&&wanted.filter(url=>url.includes('/counter/')).length===1&&deep.html.includes(loaded)&&!deep.html.includes('Loading results')&&deep.html.includes('12,345 visits since 5 Dec 2026'),`On ${route}, with the ${steps[0][0]} first, each file is read once and the page ends with its results and the count`);
  }
 }
 const tallyPrivacy=visit({route:'about',source:dated.source}).html,tallyPrivacyEl=visit({route:'about',lang:'el',source:dated.source}).html,noTallyPrivacy=visit({route:'about',source:undated.source}).html;
 check(tallyPrivacy.includes('The page also reads from GoatCounter the number of visits counted so far, to show it at the foot of the page; with that request GoatCounter again receives your IP address')&&tallyPrivacy.includes('Finland and Germany. The page also')&&tallyPrivacy.includes('details. The legal basis')&&tallyPrivacyEl.includes('Η σελίδα διαβάζει επίσης από την GoatCounter τον αριθμό των επισκέψεων')&&tallyPrivacyEl.includes('του browser σας. Νομική βάση'),'With the footer count on, the privacy notice says that the page reads it from GoatCounter');
 check(noTallyPrivacy.includes('<strong>Visit counting.</strong>')&&noTallyPrivacy.includes('Finland and Germany. The legal basis')&&!noTallyPrivacy.includes('The page also reads'),'Without the footer count the privacy notice does not mention reading it');
 // Winners of individual tournaments (winnersPanel, playerTitles, clubTitles and titlesList in
 // src/app.js). The build works them out (draw_winners in scripts/build.py); the page only shows
 // the rows it is given, and passes over one that does not fit.
 {
  const won=structuredClone(sample),first=sample.events[0].id,second=sample.events[1].id;
  won.meta={...won.meta,winners:[[first,'Women','p2','c2'],[first,'Men','p1','c1'],[second,'Men','p1',''],
   ['ttscore-no-such','Men','p1','c1'],[first,'Men','nobody','c1'],[first,'','p1','c1'],[first,'Boys','p2','no-such-club'],null,'x',[first,'Men']]};
  won.records={format:'records-v1',seasons:[],tables:{'':{}},titles:[[1,'p1',2],[2,'p2',1],[2,'nobody',1],[3,'p2',0],'x',[4,'p2']]};
  const part=(html,from)=>{const at=html.indexOf(from);return at<0?'':html.slice(at,html.indexOf('</section>',at));};
  const rowsOf=html=>html.split('<li class="winner-row">').slice(1).map(r=>r.slice(0,r.indexOf('</li>')));
  const eventEn=render('event/'+first,won,'en').html,eventPart=part(eventEn,'<section class="white-panel winners-panel">'),eventRows=rowsOf(eventPart);
  check(eventPart.includes('<h3>Winners by category</h3>')&&eventRows.length===3,'A competition lists one winner for each category that has one, and passes over rows that do not fit');
  check(eventRows.some(r=>r.includes('<span class="winner-lead">Men</span>')&&r.includes('href="#player/p1">Γιώργος Παίκτης</a>')&&r.includes('href="#club/c1">Test Club</a>')),'A winner is shown with the category and the club of the match sheets, each linked');
  check(eventRows.some(r=>r.includes('<span class="winner-lead">Boys</span>')&&r.includes('href="#player/p2"')&&!r.includes('#club/')&&!r.includes('listmeta')),'A winner whose club the page does not hold is shown without one');
  check(eventPart.includes('not taken from an announcement by the source')&&eventPart.includes('Where the results are not enough, no winner is named.'),'The panel says the winners are worked out and that some categories have none');
  check(eventEn.indexOf('winners-panel')<eventEn.indexOf('class="subtabs"')&&eventEn.indexOf('winners-panel')>eventEn.indexOf('class="results-grid'),'The winners stand between the counts and the tabs');
  check(render('event/'+first,won,'el').html.includes('<h3>Νικητές ανά κατηγορία</h3>'),'The panel is named in Greek');
  check(!render('event/'+sample.events[2].id,won,'en').html.includes('winners-panel')&&!render('event/'+first,sample,'en').html.includes('winners-panel'),'A competition without a winner on record shows no panel');
  const playerEn=render('player/p1',won,'en').html,playerPart=part(playerEn,'<section class="white-panel winners-panel" id="sec-titles">'),playerRows=rowsOf(playerPart);
  check(playerPart.includes('<h3>Tournament titles · 2</h3>')&&playerRows.length===2&&playerRows.every(r=>r.includes('href="#event/')),'An athlete page lists the titles with their number, each linked to its competition');
  const newer=[first,second].sort((a,b)=>String(won.events.find(e=>e.id===b).end_date||'').localeCompare(String(won.events.find(e=>e.id===a).end_date||'')))[0];
  check(playerRows[0].includes('href="#event/'+encodeURIComponent(newer)+'"'),'Titles are listed newest first');
  check(playerRows.some(r=>r.includes('<div class="listmeta">Men · Test Club</div>'))&&playerRows.some(r=>r.includes('<div class="listmeta">Men</div>')),'A title names its category, and the club of the match sheets where there is one');
  check(playerPart.includes('There may be more.'),'The athlete\'s list says it may not be complete');
  check(render('player/p1',sample,'en').html.indexOf('winners-panel')<0&&render('player/p1',won,'el').html.includes('<h3>Πρώτες θέσεις σε ατομικά τουρνουά · 2</h3>'),'An athlete without a title shows no list; the list is named in Greek');
  // The club page opens on its newest season; the title here was won in an earlier one.
  const clubView=render('club/c1',won,'en'),clubNewest=clubView.html;clubView.change('club-season','all');
  const clubEn=clubView.html,clubAt=clubEn.indexOf('Tournament titles by its athletes'),clubPart=clubEn.slice(clubAt,clubEn.indexOf('</p>',clubAt));
  check(!clubNewest.includes('titles by its athletes')&&clubNewest.includes(`<option value="${won.events.find(e=>e.id===first).season}"`),'A club page shows the titles of the season chosen only, and offers a season that holds one');
  check(clubAt>0&&clubPart.includes('titles by its athletes · 1</h3>')&&rowsOf(clubPart).length===1&&clubPart.includes('href="#player/p1"')&&clubPart.includes('href="#event/'+encodeURIComponent(first)+'"')&&clubPart.includes('<div class="listmeta">Men · <a class="text-link" href="#event/'),'A club page lists the titles its athletes won under its name in the season shown');
  check(clubPart.includes('Under the club named on that competition&#39;s match sheets.'),'The club\'s list says which club is meant');
  const otherClub=render('club/c2',won,'en');otherClub.change('club-season','all');
  check(!render('club/c2',sample,'en').html.includes('titles by its athletes')&&otherClub.html.includes('titles by its athletes · 1</h3>')&&otherClub.html.includes('href="#player/p2"'),'A club without a title shows no list; each club lists its own');
  const recordsEn=render('records',won,'en').html,titlePart=part(recordsEn,'<section class="white-panel record-titles">'),titleRows=titlePart.split('<li class="record-row title-row">').slice(1);
  check(titlePart.includes('<h3>Most tournament titles</h3>')&&titleRows.length===2,'The records page lists the athletes with the most titles and passes over rows that do not fit');
  check(titleRows[0].includes('<span class="record-place">1</span>')&&titleRows[0].includes('href="#player/p1"')&&titleRows[0].includes('<b>2</b> titles')&&titleRows[1].includes('<b>1</b> title<'),'A row shows the place, the athlete and the number of titles');
  check(titlePart.includes('Each category of a competition counts on its own.'),'The list says what it counts');
  check(render('records',won,'el').html.includes('<b>2</b> πρώτες θέσεις')&&!render('records',sample,'en').html.includes('record-titles'),'The count is worded in Greek, and no list is drawn without rows');
  for(const broken of [null,7,'x',{},[null]]){const odd=structuredClone(sample);odd.meta={...odd.meta,winners:broken};
   check(!render('event/'+first,odd,'en').html.includes('winners-panel')&&!render('player/p1',odd,'en').html.includes('winners-panel'),`Winners that are not a list of rows (${JSON.stringify(broken)}) draw nothing and break nothing`);}
 }
 // Search (searchHit, searchResults and the header's panel in src/app.js). What is typed is found
 // as it stands, or word by word in any order, each word starting a word of the row.
 {
  const named=structuredClone(sample);
  named.players=[{id:'httf-11',name:'ΠΑΠΑΔΟΠΟΥΛΟΣ ΛΟΥΚΑΣ'},{id:'httf-12',name:'ΠΑΠΑΔΟΠΟΥΛΟΣ ΜΙΧΑΛΗΣ'},{id:'httf-13',name:'ΛΟΥΚΑΣ ΓΕΩΡΓΙΟΣ'},{id:'httf-14',name:'ΚΩΝΣΤΑΝΤΙΝΟΠΟΥΛΟΣ ΚΩΝΣΤΑΝΤΙΝΟΣ-ΠΑΝΑΓΙΩΤΗΣ',aliases:'ΚΩΝΣΤΑΝΤΙΝΟΠΟΥΛΟΣ ΚΩΣΤΑΣ'}];
  named.matches=[];named.rankings=[];named.fixtures=[];
  const found=(typed,route='home',box='search-home')=>{const view=render(route,named,'en');typeInto(view,box,typed);return [...view.html.matchAll(/<a class="search-hit" href="#player\/([^"]*)">/g)].map(m=>decodeURIComponent(m[1])).sort().join(' ');};
  check(found('ΠΑΠΑΔΟΠΟΥΛΟΣ ΛΟΥΚΑΣ')==='httf-11','Surname then first name finds the athlete, as before');
  check(found('ΛΟΥΚΑΣ ΠΑΠΑΔΟΠΟΥΛΟΣ')==='httf-11','First name then surname finds the same athlete');
  check(found('ΠΑΠΑΔ ΛΟΥΚ')==='httf-11'&&found('λουκ παπαδ')==='httf-11','Two parts of words find the athlete, in either order');
  check(found('loukas papadopoulos')==='httf-11'&&found('Papad Louk')==='httf-11','Latin letters find the athlete word by word too');
  check(found('λουκάς παπαδόπουλος')==='httf-11','Accents and small letters change nothing');
  check(found('ΠΑΠΑΔΟΠΟΥΛΟΣ Λ')==='httf-11'&&found('ΠΑΠΑΔΟΠΟΥΛΟΣ Μ')==='httf-12','A surname and the first letter of a first name still narrow to that athlete: a word must start a word');
  check(found('ΠΑΠΑΔΟΠΟΥΛΟΣ')==='httf-11 httf-12'&&found('ΛΟΥΚΑΣ')==='httf-11 httf-13','One word finds everyone who has it');
  check(found('ΔΟΠΟΥΛΟΣ')==='httf-11 httf-12'&&found('ΔΟΠΟΥΛΟΣ ΛΟΥΚΑΣ')==='httf-11'&&found('ΛΟΥΚΑΣ ΔΟΠΟΥΛΟΣ')==='','What is typed may be the middle of a name as it stands, as before; words in another order each start a word');
  check(found('ΠΑΝΑΓ ΚΩΝΣΤΑΝΤΙΝΟΠ')==='httf-14'&&found('ΚΩΝΣΤΑΝΤΙΝΟΣ-ΠΑΝ')==='httf-14'&&found('ΚΩΣΤΑΣ ΚΩΝΣΤΑΝΤΙΝΟΠΟΥΛΟΣ')==='httf-14','A name in two parts is found by either, and another spelling by its words');
  const none=render('home',named,'en');typeInto(none,'search-home','ΛΟΥΚΑΣ ΞΞΞ');
  check(found('ΛΟΥΚΑΣ ΞΞΞ')===''&&none.html.includes('<p class="search-none">There are no records matching this selection.</p>'),'A word that nobody has finds nobody');
  check(found('12')==='httf-12'&&found('  ')===''&&found(' - ')==='httf-14','A registration number still finds its athlete; spaces alone search for nothing');
  const roster=render('players',named,'en');roster.search('ΛΟΥΚΑΣ ΠΑΠΑΔΟΠΟΥΛΟΣ');
  check(roster.html.includes('>ΠΑΠΑΔΟΠΟΥΛΟΣ ΛΟΥΚΑΣ<')&&!roster.html.includes('>ΠΑΠΑΔΟΠΟΥΛΟΣ ΜΙΧΑΛΗΣ<')&&!roster.html.includes('>ΛΟΥΚΑΣ ΓΕΩΡΓΙΟΣ<'),'The Athletes list finds by words in any order too');
  const firstEvent=named.events[0],turned=firstEvent.name.split(/\s+/).slice(0,3).reverse().join(' '),eventHome=render('home',named,'en');typeInto(eventHome,'search-home',turned);
  check(firstEvent.name.split(/\s+/).length>2&&eventHome.html.includes(`<a class="search-hit" href="#event/${encodeURIComponent(firstEvent.id)}">`),'A competition is found by the words of its name in another order');
  // The header's search: a button on every page but the home page, which has its own box in view.
  const opened=html=>html.includes('id="search-panel"');
  check(!render('home',named,'en').html.includes('id="search-open"'),'The home page has its own search box and no button for another');
  for(const route of ['events','players','clubs','rankings','h2h','records','about','event/'+firstEvent.id,'player/httf-11','club/c1','nowhere']){
   const view=render(route,named,'en');
   check(view.html.includes('id="search-open"')&&view.html.includes('aria-expanded="false" aria-controls="search-panel"')&&!opened(view.html),`The ${route} page offers the search, closed`);
  }
  const top=render('player/httf-12',named,'en'),pageOnly=html=>html.slice(html.indexOf('<main'));
  const before=pageOnly(top.html);
  top.click('search-open');
  check(opened(top.html)&&top.html.includes('aria-expanded="true"')&&top.html.includes('<input class="control" type="search" id="search-all"')&&top.html.includes('aria-label="Search the archive"')&&pageOnly(top.html)===before,'The button opens a panel with a search box above the page, which stays as it was');
  check(top.html.indexOf('id="search-panel"')<top.html.indexOf('</header>')&&top.html.split('<h1').length-1===1,'The panel is part of the header and adds no heading');
  typeInto(top,'search-all','ΛΟΥΚΑΣ ΠΑΠΑΔΟΠΟΥΛΟΣ');
  check(top.html.includes('<a class="search-hit" href="#player/httf-11">')&&top.html.includes('value="ΛΟΥΚΑΣ ΠΑΠΑΔΟΠΟΥΛΟΣ"')&&top.html.includes('aria-live="polite"')&&pageOnly(top.html)===before,'Typing lists what is found under the box and keeps what was typed');
  // In a browser only the results are drawn again: the page under the panel is not rebuilt per keystroke.
  const box={innerHTML:''},known=top.context.document.getElementById,drawnBefore=top.html;
  top.context.document.getElementById=id=>id==='search-all-results'?box:known(id);
  typeInto(top,'search-all','ΜΙΧΑΛΗΣ');
  check(box.innerHTML.includes('href="#player/httf-12"')&&!box.innerHTML.includes('httf-11')&&top.html===drawnBefore,'A keystroke redraws the results alone');
  top.context.document.getElementById=known;
  let went='';const enterIn=(view,id,href)=>view.handlers.keydown({key:'Enter',preventDefault(){went=href},target:{id,matches:sel=>sel.split(',').includes('#'+id),parentElement:{querySelector:sel=>sel==='.searchresults a'&&href?{getAttribute:()=>href}:null}}});
  enterIn(top,'search-all','#player/httf-12');
  check(went==='#player/httf-12'&&top.context.location.hash==='#player/httf-12','Enter opens the first result');
  went='';enterIn(top,'search-all','');check(went==='','Enter with nothing found does nothing');
  top.handlers.hashchange();
  check(!opened(top.html)&&top.html.includes('aria-expanded="false"')&&!top.html.includes('ΜΙΧΑΛΗΣ"'),'Going to a result closes the panel and forgets what was typed');
  top.click('search-open');typeInto(top,'search-all','ΛΟΥΚ');top.handlers.keydown({key:'Escape',target:{}});
  check(!opened(top.html),'Escape closes the panel');
  top.click('search-open');
  check(opened(top.html)&&top.html.includes('id="search-all" autocomplete="off" placeholder="Search competitions, players or clubs..." value=""'),'Opened again, the box is empty');
  top.click('search-close');check(!opened(top.html),'The close button closes the panel');
  top.handlers.keydown({key:'Escape',target:{}});check(!opened(top.html),'Escape with the panel closed changes nothing');
  // The page drawn again while someone types (a result file or a new release arriving) leaves the cursor in the box.
  const busy=render('player/httf-12',named,'en');busy.click('search-open');typeInto(busy,'search-all','ΛΟΥ');
  let refocused=0,caret=null;const liveBox={id:'search-all',value:'ΛΟΥ',selectionStart:2,focus(){refocused++},setSelectionRange(a,b){caret=[a,b]}},knownEl=busy.context.document.getElementById;
  busy.context.document.activeElement=liveBox;busy.context.document.getElementById=id=>id==='search-all'?liveBox:knownEl(id);
  busy.click('scope-all');
  check(refocused===1&&caret&&caret[0]===2&&caret[1]===2&&busy.html.includes('value="ΛΟΥ"'),'A redraw of the page under the open panel keeps the cursor in the search box');
  busy.context.document.activeElement={id:'search-open'};refocused=0;busy.click('scope-all');
  check(refocused===0,'A redraw moves the cursor nowhere when it was not in the search box');
  busy.context.document.activeElement=liveBox;busy.handlers.keydown({key:'Escape',target:{}});
  check(!busy.html.includes('id="search-panel"'),'Escape from the box still closes the panel');
  busy.context.document.getElementById=knownEl;
  const listPage=render('players',named,'en');listPage.click('search-open');typeInto(listPage,'search-all','ΛΟΥΚΑΣ');
  check(listPage.html.includes('>ΠΑΠΑΔΟΠΟΥΛΟΣ ΜΙΧΑΛΗΣ<')&&listPage.html.includes('id="search-roster"')&&/id="search-roster"[^>]*value=""/.test(listPage.html),'The header\'s search does not filter the list of the page under it');
  const greek=render('players',named,'el');greek.click('search-open');
  check(greek.html.includes('aria-label="Αναζήτηση στο αρχείο"')&&greek.html.includes('aria-label="Κλείσιμο αναζήτησης"'),'The search button and its panel are named in Greek');
  const homeEnter=render('home',named,'en');typeInto(homeEnter,'search-home','ΛΟΥΚΑΣ');went='';enterIn(homeEnter,'search-home','#player/httf-11');
  check(went==='#player/httf-11','Enter in the home page\'s box opens the first result too');
 }
 // Shorter athlete pages on a phone (clip, clipRows, tagId and the jump row in src/app.js): shortcuts
 // to the page's sections, and long lists that start with their first rows. Every row is in the
 // page; the stylesheet hides the rest on a phone until "show all" is pressed.
 {
  const long=structuredClone(sample),ids=long.events.map(e=>e.id);
  long.matches=Array.from({length:20},(_,i)=>({id:'lm'+i,event_id:ids[i%ids.length],date:`2026-02-${String(i+1).padStart(2,'0')}`,player1_id:'p1',player2_id:'p2',winner_id:'p1',score1:3,score2:0,status:'completed',source_url:'https://app.ttscore.io/test'}));
  long.doubles=Array.from({length:8},(_,i)=>({id:'ld'+i,event_id:ids[0],date:`2026-02-${String(i+1).padStart(2,'0')}`,side1_name:'A / B',side2_name:'C / D',winner_side:'1',status:'completed',score1:3,score2:1,games:[],source_url:'https://app.ttscore.io/test',identity_status:'resolved_members',player1_id:'p1',partner1_id:'p2',player2_id:'x1',partner2_id:'x2'}));
  long.meta={...long.meta,winners:ids.slice(0,7).map(id=>[id,'Men','p1','c1'])};
  const trail={state:null,replaceState(s){this.state=s}},view=render('player/p1',long,'en',undefined,{history:trail});
  const press=(attr,value)=>view.handlers.click({target:{closest:sel=>sel===`[${attr}]`?{getAttribute:()=>value}:null}});
  const held=key=>{const open=`<div data-clip="${key}">`,shut=`<div class="clip" data-clip="${key}">`;return view.html.includes(shut)?'shut':view.html.includes(open)?'open':'none';};
  const sectionOf=key=>{const at=view.html.indexOf(`data-clip="${key}">`);return view.html.slice(at,view.html.indexOf('</table>',at)>0&&key!=='titles'?view.html.indexOf('</table>',at):view.html.indexOf('</ul>',at));};
  const extra=key=>sectionOf(key).split(' data-extra').length-1,rowsIn=key=>sectionOf(key).split(key==='titles'?'<li':'<tr><td>').length-1+(key==='titles'?0:extra(key));
  check(['titles','events','history','doubles'].every(k=>held(k)==='shut'),'An athlete page with long lists starts each of them shut');
  check(extra('titles')===2&&extra('events')===ids.length-8&&extra('history')===5&&extra('doubles')===2,'Each list keeps its first rows in view (5 titles, 8 competitions, 15 matches, 6 doubles) and marks the rest');
  check(rowsIn('titles')===7&&rowsIn('history')===20&&rowsIn('doubles')===8,'Every row is in the page, shown or not');
  check(view.html.includes('data-show-all="titles">Show all · 7</button>')&&view.html.includes(`data-show-all="events">Show all · ${ids.length}</button>`)&&view.html.includes('data-show-all="history">All matches on this page · 20</button>')&&view.html.includes('data-show-all="doubles">Show all · 8</button>'),'Each list has a button that says how many rows it holds');
  press('data-show-all','events');
  check(held('events')==='open'&&!view.html.includes('data-show-all="events"')&&held('history')==='shut'&&held('titles')==='shut'&&held('doubles')==='shut','"Show all" opens that list alone and removes its button');
  view.click('scope-individual');view.click('scope-all');
  check(held('events')==='open'&&held('history')==='shut','A redraw of the page leaves an opened list open');
  press('data-show-all','history');press('data-show-all','nonsense');press('data-show-all','history');
  check(held('history')==='open'&&view.context.location.hash==='#player/p1','A second press or an unknown list changes nothing');
  view.context.window.scrollY=2400;view.handlers.click({target:{closest(sel){return sel==='a[href]'?{}:null}}});
  check(trail.state&&trail.state.place&&trail.state.place.s.profileAll==='events history','Following a link saves which lists were open');
  const saved=trail.state;
  navigate(view,'player/p2');
  check(held('history')==='shut'&&held('events')==='shut','Another athlete\'s page starts with its lists shut');
  trail.state=saved;let landed=null;view.context.window.scrollTo=o=>{landed=o};navigate(view,'player/p1');
  check(held('events')==='open'&&held('history')==='open'&&held('doubles')==='shut'&&landed&&landed.top===2400,'Back finds the lists as they were left, at the same place');
  trail.state={place:{hash:'#player/p1',y:0,s:{profileAll:7}}};navigate(view,'player/p1');
  check(held('events')==='shut','A saved value of another kind is not taken');
  const greek=render('player/p1',long,'el').html;
  check(greek.includes('data-show-all="events">Εμφάνιση όλων · '+ids.length+'</button>')&&greek.includes('data-show-all="history">Όλοι οι αγώνες της σελίδας · 20</button>'),'The buttons are worded in Greek');
  const short=render('player/p1',sample,'en').html;
  check(!short.includes('data-clip=')&&!short.includes('data-extra')&&!short.includes('data-show-all'),'A short list has no button and marks no row');
  check(!render('event/'+ids[0],long,'en').html.includes('data-extra')&&!render('event/'+ids[0],long,'en').html.includes('data-clip'),'A competition\'s doubles list is not shortened');
  // The shortcuts: one for each section the page has, as buttons, never as links.
  const page=render('player/p1',long,'en'),nav=page.html.slice(page.html.indexOf('<nav class="jump"'),page.html.indexOf('</nav>',page.html.indexOf('<nav class="jump"')));
  const targets=[...nav.matchAll(/<button type="button" class="chip" data-jump="([^"]+)">([^<]+)<\/button>/g)].map(m=>[m[1],m[2]]);
  check(nav.includes('aria-label="Sections of the page"')&&JSON.stringify(targets)===JSON.stringify([['sec-ranking','Ranking'],['sec-journey','Journey'],['sec-titles','Titles'],['sec-insights','Breakdown'],['sec-seasons','By season'],['sec-events','Competitions'],['sec-history','Matches'],['sec-doubles','Doubles']]),'An athlete page names its sections in a row of shortcuts, in the order of the page');
  check(targets.every(([id])=>page.html.split(` id="${id}"`).length-1===1)&&!page.html.includes('href="#sec-'),'Each shortcut points at one element of the page and none is a link');
  check(page.html.indexOf('<nav class="jump"')>page.html.indexOf('</h1>')&&page.html.indexOf('<nav class="jump"')<page.html.indexOf('id="sec-ranking"'),'The shortcuts stand under the page\'s head, above its first section');
  const bare=structuredClone(sample);bare.matches=[];bare.rankings=[];bare.doubles=[];
  check(!render('player/p2',bare,'en').html.includes('class="jump"'),'A page with next to nothing on it has no shortcuts');
  const partly=render('player/p1',sample,'en').html;
  check(partly.includes('data-jump="sec-history"')&&!partly.includes('data-jump="sec-doubles"')&&!partly.includes('data-jump="sec-titles"'),'A section the page does not have gets no shortcut');
  let scrolled=null,focused=null;const section={getBoundingClientRect:()=>({top:900}),setAttribute(name,value){this[name]=value},focus(o){focused=o}},known=page.context.document.getElementById;
  page.context.document.getElementById=id=>id==='sec-history'?section:known(id);page.context.document.querySelector=sel=>sel==='.topbar'?{offsetHeight:98}:null;
  page.context.window.scrollY=300;page.context.window.scrollTo=o=>{scrolled=o};
  page.handlers.click({target:{closest:sel=>sel==='[data-jump]'?{getAttribute:()=>'sec-history'}:null}});
  check(scrolled&&scrolled.top===900+300-98-12&&section.tabindex==='-1'&&focused&&focused.preventScroll===true&&page.context.location.hash==='#player/p1','A shortcut scrolls its section to just under the header, moves the keyboard there and leaves the address alone');
  scrolled=null;page.handlers.click({target:{closest:sel=>sel==='[data-jump]'?{getAttribute:()=>'sec-gone'}:null}});
  check(scrolled===null,'A shortcut to a section that is not there does nothing');
  check(render('player/p1',long,'el').html.includes('<nav class="jump" aria-label="Ενότητες της σελίδας">')&&render('player/p1',long,'el').html.includes('data-jump="sec-history">Αγώνες</button>'),'The shortcuts are worded in Greek');
 }
 // A page has one top-level heading: its visible title, or a hidden one where the page opens with
 // its search box (Competitions, Athletes). Drawn from the small sample: tests/every_page.js holds
 // every page of the build to the same rule, and drawing the whole archive here costs a second each time.
 for(const lang of ['el','en']){
  for(const route of ['home','events','players','clubs','rankings','h2h','curves','records','about','feedback','event/'+sample.events[0].id,...sample.players.slice(0,1).map(p=>'player/'+p.id),...sample.clubs.slice(0,1).map(c=>'club/'+c.id),'nowhere']){
   const html=render(route,sample,lang).html,count=html.split('<h1').length-1;
   check(count===1,`The ${route} page (${lang}) has one top-level heading, not ${count}`);
  }
 }
 const hiddenTitles=[['events','el','Διοργανώσεις'],['events','en','Competitions'],['players','el','Αθλητές'],['players','en','Players']];
 for(const [route,lang,title] of hiddenTitles)check(render(route,sample,lang).html.includes(`<h1 class="sr-only">${title}</h1>`),`The ${route} page (${lang}) names itself to a screen reader`);
 console.log(`PASS: ${checks} total frontend behavior checks`);
}
hostedChecks().catch(error=>{console.error(error);process.exitCode=1;});
