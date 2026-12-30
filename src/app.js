(() => {
'use strict';
const db = JSON.parse(document.getElementById('site-data').textContent);
// Builds store ranking rows compactly (per-snapshot fields once); plain arrays also work.
function unpackRankings(value){
 if(Array.isArray(value))return value;
 if(!value||value.format!=='ranking-snapshots-v1')return null;
 const snapshots=value.snapshots.map(([date,category,source_id,source_url])=>({date,category,source_id,source_url}));
 // A row may end with its position in the category's previous list (0: not in it).
 return value.rows.map(([s,player_id,rank,points,club,previous_rank])=>({...snapshots[s],player_id,rank,points,club_id:value.clubs[club],...(previous_rank===undefined?{}:{previous_rank})}));
}
db.rankings=unpackRankings(db.rankings)||[];
db.standings=db.standings||[];
// Builds attach both players' official positions on the day of each match (see build.py).
function unpackMatchRanks(value){
 const map=new Map();
 if(!value||value.format!=='match-ranks-v1')return map;
 for(const [id,[d,c,first,second]] of Object.entries(value.rows))map.set(id,{date:value.dates[d],category:value.categories[c],first,second});
 return map;
}
db.matchRanks=unpackMatchRanks(db.match_ranks);
// Team-match counts per club from the build: {club id: [[event id, player id, played, won]]}.
db.clubPlayers=db.club_players||{};
const app = document.getElementById('app');
const dictionary = {
 el:{home:'Αρχική',events:'Διοργανώσεις',players:'Αθλητές',clubs:'Σωματεία',rankings:'Κατατάξεις',h2h:'Head to head',about:'Σχετικά',archive:'ΑΡΧΕΙΟ ΑΓΩΝΩΝ ΕΛΛΑΔΑΣ',heroTitle:'Η ιστορία του ελληνικού',heroHighlight:'πινγκ πονγκ.',heroCopy:'Διοργανώσεις, αγώνες, αθλητές και στατιστικά, σε ένα ενιαίο, ανοικτό αρχείο. Με τεκμηρίωση από τις πρωτογενείς πηγές.',seeEvents:'Εξερεύνηση διοργανώσεων',howItWorks:'Πώς λειτουργεί',sourceEvents:'Διοργανώσεις στο αρχείο',playersIndexed:'Αθλητές με δεδομένα',matchesVerified:'Επαληθευμένοι αγώνες',seasons:'Αγωνιστικές περίοδοι',verifiedSources:'Επαληθευμένες πηγές',dataPending:'Η πρώτη έκδοση περιλαμβάνει πραγματικές καταχωρίσεις διοργανώσεων από το TTScore. Τα αναλυτικά αποτελέσματα, οι αθλητές και οι κατατάξεις δεν έχουν εισαχθεί ακόμη· δεν εμφανίζουμε υποθετικά δεδομένα.',viewSource:'Δείτε στο TTScore',latestEvents:'Αρχείο διοργανώσεων',latestDesc:'Επιλεγμένες, επιβεβαιωμένες εγγραφές με σύνδεσμο στην επίσημη πηγή.',allEvents:'Όλες οι διοργανώσεις',noMatches:'Δεν υπάρχουν ακόμα εισαγμένοι και επαληθευμένοι αγώνες για αυτή τη διοργάνωση.',filterAll:'Όλοι οι τύποι',allSeasons:'Όλες οι περίοδοι',league:'Διασυλλογικό',open:'Open',cup:'Κύπελλο',finals:'Τελική φάση',search:'Αναζήτηση διοργάνωσης, αθλητή ή σωματείου...',date:'Ημερομηνία',region:'Περιοχή',type:'Τύπος',season:'Περίοδος',source:'Πηγή',results:'Αποτελέσματα',sourceRecord:'Πρωτότυπη εγγραφή',details:'Στοιχεία',name:'Όνομα',club:'Σωματείο',rank:'Θέση',points:'Βαθμοί',category:'Κατηγορία',opponent:'Αντίπαλος',score:'Σκορ',round:'Φάση',status:'Κατάσταση',playerHistory:'Ιστορικό αγώνων',rankHistory:'Ιστορικό κατάταξης',wins:'Νίκες',losses:'Ήττες',winRate:'Ποσοστό νικών',filter:'Φίλτρα',noPlayers:'Δεν έχουν εισαχθεί ακόμα εγγραφές αθλητών.',noClubs:'Δεν έχουν εισαχθεί ακόμα εγγραφές σωματείων.',noRankings:'Δεν έχουν εισαχθεί ακόμα επίσημα στιγμιότυπα κατατάξεων.',compare:'Σύγκριση αθλητών',noH2H:'Δεν υπάρχουν επαληθευμένοι μεταξύ τους αγώνες στη βάση.',selectTwo:'Επιλέξτε δύο διαφορετικούς αθλητές για τη σύγκριση.',missingPlayers:'Η σύγκριση θα ενεργοποιηθεί μετά την εισαγωγή ιστορικών αγώνων.',sourceOnly:'Στοιχεία διοργάνωσης',recorded:'Καταγεγραμμένοι αγώνες',fixtures:'Ομαδικές συναντήσεις',relatedPlayers:'Αθλητές διοργάνωσης',allPlayers:'Κατάλογος αθλητών',allClubs:'Κατάλογος σωματείων',tableEmpty:'Δεν υπάρχουν εγγραφές για αυτή την επιλογή.',overview:'Επισκόπηση',history:'Ιστορικό',view:'Προβολή',verified:'Πηγή επιβεβαιωμένη',statsNotComplete:'Τα στατιστικά αφορούν μόνο τους εισαγμένους αγώνες. Δεν είναι πλήρες ιστορικό καριέρας.',sourcePolicy:'Κάθε αποτέλεσμα διατηρεί τον σύνδεσμο της αρχικής πηγής και ελέγχεται πριν εμφανιστεί.',openData:'Ανοιχτός κώδικας · χωρίς συνδρομές',siteFooter:'Ανεξάρτητο έργο · Δεν αποτελεί επίσημη υπηρεσία της ΕΦΟΕπΑ.',dataTransparency:'Διαφάνεια δεδομένων',dataTransparencyText:'Οι διοργανώσεις καταχωρίζονται με αναφορά στις δημόσιες σελίδες του TTScore. Μέχρι να επαληθευθεί η εισαγωγή των αγώνων, οι αναλύσεις παραμένουν κενές. Οι μεταγενέστερες εισαγωγές ελέγχονται για μοναδικά αναγνωριστικά, βαθμολογίες και πηγές.',architecture:'Απλή αρχιτεκτονική',architectureText:'Στατικά αρχεία HTML και αποτελεσμάτων, Python για τις εισαγωγές και δημοσίευση μέσω GitHub Pages. Δεν απαιτούνται διακομιστής, εμπορική βάση δεδομένων ή εξωτερικές JavaScript βιβλιοθήκες.',importPlan:'Πώς προστίθενται αποτελέσματα',importPlanText:'Με εισαγωγή δομημένων αρχείων CSV (αθλητές, σωματεία, αγώνες, επίσημες κατατάξεις). Ο εισαγωγέας επικυρώνει τις αναφορές και δημιουργεί αυτόματα τον ιστότοπο. Η απευθείας σύνδεση TTScore απαιτεί επιβεβαίωση του τρόπου πρόσβασης.',dataPendingShort:'Σε αναμονή εισαγωγής',loadMore:'Περισσότερα',latestRecords:'Τελευταίες διοργανώσεις',clubFixtures:'Ομαδικές συναντήσεις',individualMatches:'Ατομικοί αγώνες',goBack:'Επιστροφή',pageMissing:'Η σελίδα δεν βρέθηκε',pageMissingText:'Δεν υπάρχει σελίδα σε αυτή τη διεύθυνση. Ο σύνδεσμος μπορεί να είναι παλιός ή λανθασμένος.',noEvents:'Δεν βρέθηκαν διοργανώσεις.',fromSource:'Πηγή: TTScore / ΕΦΟΕπΑ',noFixtures:'Δεν υπάρχουν εισαγμένες ομαδικές συναντήσεις.',noRankData:'Δεν υπάρχουν επίσημες κατατάξεις για τον αθλητή.',recordSource:'Προβολή πηγής',howMany:'αποτελέσματα',importStatus:'Κατάσταση κάλυψης'},
 en:{home:'Home',events:'Competitions',players:'Players',clubs:'Clubs',rankings:'Rankings',h2h:'Head to head',about:'About',archive:'GREEK TABLE TENNIS ARCHIVE',heroTitle:'The history of Greek',heroHighlight:'table tennis.',heroCopy:'Competitions, matches, athletes and statistics, all connected in one open, source-attributed archive.',seeEvents:'Explore competitions',howItWorks:'How it works',sourceEvents:'Catalogued competitions',playersIndexed:'Players with data',matchesVerified:'Verified matches',seasons:'Seasons represented',verifiedSources:'Source verified',dataPending:'The first release includes real event listings verified against TTScore. Detailed results, players and rankings have not yet been imported; no results or statistics are invented.',viewSource:'View on TTScore',latestEvents:'Competition archive',latestDesc:'Selected, verified competition listings linking directly to the source.',allEvents:'All competitions',noMatches:'No imported and verified matches for this event yet.',filterAll:'All types',allSeasons:'All seasons',league:'Team league',open:'Open',cup:'Cup',finals:'Finals',search:'Search competitions, players or clubs...',date:'Date',region:'Region',type:'Type',season:'Season',source:'Source',results:'Results',sourceRecord:'Original record',details:'Details',name:'Name',club:'Club',rank:'Rank',points:'Points',category:'Category',opponent:'Opponent',score:'Score',round:'Round',status:'Status',playerHistory:'Match history',rankHistory:'Ranking history',wins:'Wins',losses:'Losses',winRate:'Win percentage',filter:'Filters',noPlayers:'No player records have been imported yet.',noClubs:'No club records have been imported yet.',noRankings:'No official ranking snapshots have been imported yet.',compare:'Compare players',noH2H:'There are no verified matches between these players in this dataset.',selectTwo:'Select two distinct players to compare.',missingPlayers:'Comparison becomes available when historical match records have been imported.',sourceOnly:'Event metadata',recorded:'Recorded matches',fixtures:'Team fixtures',relatedPlayers:'Competition players',allPlayers:'Player directory',allClubs:'Club directory',tableEmpty:'There are no records matching this selection.',overview:'Overview',history:'History',view:'View',verified:'Source verified',statsNotComplete:'Statistics are based only on imported matches, not necessarily complete career histories.',sourcePolicy:'Every result retains a source link and is checked before publication.',openData:'Open-source · no subscriptions',siteFooter:'Independent project · Not an official service of the Greek federation.',dataTransparency:'Data transparency',dataTransparencyText:'Event listings are associated with their original public TTScore pages. Analytics stay empty until match ingestion is verified. Future imports validate stable identities, scores and source provenance.',architecture:'Simple architecture',architectureText:'Static HTML and result files, Python data imports and publication through GitHub Pages. No application server, commercial database or JavaScript libraries required.',importPlan:'Importing match results',importPlanText:'Structured CSV files for players, clubs, matches and official rankings feed the validator and static site builder. A direct TTScore connector depends on confirming the permitted access/export method.',dataPendingShort:'Awaiting import',loadMore:'Load more',latestRecords:'Latest competitions',clubFixtures:'Team fixtures',individualMatches:'Individual matches',goBack:'Back',pageMissing:'Page not found',pageMissingText:'There is no page at this address. The link may be old or mistyped.',noEvents:'No competitions match.',fromSource:'Source: TTScore / HTTF',noFixtures:'No imported team fixtures.',noRankData:'No official ranking data for this player.',recordSource:'View source',howMany:'results',importStatus:'Data coverage'}
};
Object.assign(dictionary.el, {
 availableThrough:'Μερικά αποτελέσματα έως',notStarted:'Δεν είχε ξεκινήσει στην ημερομηνία αναφοράς',
 noPlayerMatches:'Δεν έχουν εισαχθεί ακόμη ολοκληρωμένοι αγώνες απλού για αυτόν τον αθλητή. Αυτό δεν σημαίνει ότι δεν έχει αγωνιστεί. Οι κατατάξεις εισάγονται ξεχωριστά από το ιστορικό αγώνων.',noDoubles:'Δεν έχουν εισαχθεί αποτελέσματα διπλού για αυτή την επιλογή.',
 categoryViews:'ελεγμένες προβολές φάσης/κατηγορίας',checked:'Ελέγχθηκε',pending:'Σε αναμονή εισαγωγής',deferred:'Αναβλήθηκε',sourceIssues:'Εγγραφές για έλεγχο ή αποκλεισμό',withResults:'Με αποτελέσματα',coverageReport:'Αναφορά κάλυψης',provenanceReport:'Τεκμηρίωση πηγών',notFinished:'Δεν είχε ολοκληρωθεί στην ημερομηνία αναφοράς',undated:'Άγνωστες ημερομηνίες', phaseCategories:'επιλογές φάσης/κατηγορίας',singlesPhase:'Φάση ατομικών',allPhases:'Όλες οι φάσεις',doubles:'Διπλά',groups:'Όμιλοι',knockout:'Νοκ άουτ',consolation:'Παρηγοριά',sourcePairs:'Ονόματα ζευγαριών όπως στην πηγή· χωρίς σύνδεση αθλητών',resolvedPairs:'Τα μέλη του ζευγαριού έχουν ταυτοποιηθεί',completed:'Ολοκληρωμένος',walkover:'Άνευ αγώνα',retired:'Εγκατάλειψη',cancelled:'Ακυρωμένος',scheduled:'Προγραμματισμένος',
 matchesVerified:'Επικυρωμένοι αγώνες',latestDesc:'Διοργανώσεις από τον δημόσιο κατάλογο TTScore. Η κάλυψη αποτελεσμάτων παραμένει μερική.',
 dataPending:'Οι καταχωρίσεις διοργανώσεων δεν αποτελούν πλήρες ιστορικό αποτελεσμάτων. Δεν υπάρχουν εισαγμένα αποτελέσματα για αυτή την επιλογή.',
 dataTransparencyText:'Εισαγωγή από τις δημόσιες φόρμες και τα φύλλα αγώνων του TTScore. Κάθε παρτίδα διατηρεί αιτήματα, χρόνο ανάκτησης και SHA-256. Η επικύρωση ελέγχει τη συνέπεια· δεν πιστοποιεί την ακρίβεια της αρχικής πηγής.',
 legacy:'Παλαιά καταχώριση· απουσιάζει από τον τρέχοντα κατάλογο',verified:'Καταχώριση πηγής',recordSource:'Προβολή πηγής',snapshot:'Στιγμιότυπο',latest:'Τελευταίο ανά κατηγορία',
 games:'Σετ',previous:'Προηγούμενα',next:'Επόμενα',coverage:'Μερική ιστορική κάλυψη',draws:'Ισοπαλίες',
 playerOne:'Πρώτος αθλητής',playerTwo:'Δεύτερος αθλητής',
 sourceId:'Αναγνωριστικό πηγής',unknown:'Άγνωστος τύπος',fixtureStats:'Στατιστικά ομαδικών συναντήσεων',
 rankingDate:'Ημερομηνία κατάταξης',importPlanText:'Ο εισαγωγέας Python αποθηκεύει δημόσιες αποκρίσεις, αναγνωρίζει αθλητές με τον αριθμό μητρώου και επικυρώνει CSV. Αμφίβολες εγγραφές αναφέρονται για έλεγχο. Δεν έχουν εισαχθεί όλα τα πρωταθλήματα ή στιγμιότυπα.',
 });
Object.assign(dictionary.en, {
 availableThrough:'Partial results through',notStarted:'Not started by the reference date',
 noPlayerMatches:'No completed singles results have been imported for this player yet. This does not mean they have never played. Rankings are imported separately from match history.',noDoubles:'No doubles results have been imported for this selection.',
 categoryViews:'phase/category views checked',checked:'Checked',pending:'Awaiting import',deferred:'Deferred',sourceIssues:'Records excluded or requiring review',withResults:'With results',coverageReport:'Coverage report',provenanceReport:'Source provenance',notFinished:'Not finished by the reference date',undated:'Unknown dates', phaseCategories:'phase/category selections',singlesPhase:'Singles phase',allPhases:'All phases',doubles:'Doubles',groups:'Groups',knockout:'Knockout',consolation:'Consolation',sourcePairs:'Source pair labels; individual identities unresolved',resolvedPairs:'Pair members identified',completed:'Completed',walkover:'Walkover',retired:'Retired',cancelled:'Cancelled',scheduled:'Scheduled',
 matchesVerified:'Validated matches',latestDesc:'Events from the public TTScore catalog. Result coverage remains partial.',
 dataPending:'Event listings do not constitute a complete results archive. No results have been imported for this selection.',
 dataTransparencyText:'Imported from public TTScore search forms and match sheets. Each batch retains requests, retrieval times and SHA-256 hashes. Validation checks consistency; it does not certify the original source as error-free.',
 legacy:'Legacy listing; absent from current catalog',verified:'Source record',snapshot:'Snapshot',latest:'Latest per category',games:'Games',previous:'Previous',next:'Next',
 coverage:'Partial historical coverage',draws:'Draws',playerOne:'First player',playerTwo:'Second player',
 sourceId:'Source identifier',unknown:'Unknown type',
 fixtureStats:'Team fixture statistics',rankingDate:'Ranking date',
 importPlanText:'The Python importer caches public responses, links athletes by federation registration number and validates CSV records. Ambiguous records are reported for review. Not all competitions or ranking snapshots have been imported.'
 });
Object.assign(dictionary.el,{kind_individual:"Ατομικό τουρνουά",kind_team_league:"Ομαδικό · βαθμολογία",kind_team_cup:"Ομαδικό · νοκ άουτ",kind_unchecked:"Δεν έχει ελεγχθεί ακόμη",onlyResults:"Μόνο με αποτελέσματα",matchesShort:"αγώνες",playersShort:"αθλητές",eventList:"Λίστα διοργανώσεων",noResultsYet:"Ελέγχθηκε· χωρίς αποτελέσματα απλού",matchesTab:"Αγώνες",winner:"Νικητής",played:"Αγώνες",eventsPlayed:"Συμμετοχές σε διοργανώσεις",bySeason:"Ανά αγωνιστική περίοδο",scope_all:"Όλες οι διοργανώσεις",scope_individual:"Ατομικά τουρνουά",scope_team:"Ομαδικές διοργανώσεις",regNo:"ΑΜ",showMatches:"Αγώνες",allCategories:"Όλες οι κατηγορίες",sortBy:"Ταξινόμηση",sort_rank:"Ταξινόμηση: θέση κατάταξης",sort_played:"Ταξινόμηση: περισσότεροι αγώνες",sort_name:"Ταξινόμηση: αλφαβητικά",anyRanking:"Όλοι οι αθλητές",move:"Μεταβολή",snapYear:"Έτος",snapMonth:"Μήνας",snapLatest:"Πιο πρόσφατη",playerList:"Λίστα αθλητών",unranked:"Χωρίς επίσημη κατάταξη",noMatchesImported:"Χωρίς εισαγμένους αγώνες",record:"Νίκες–Ήττες",planned:"Προγραμματισμένη",plannedToday:"Προγραμματισμένη για σήμερα",plannedPast:"Αναμένονται αποτελέσματα",themeChange:"Αλλαγή εμφάνισης",themeNow:"τώρα",theme_auto:"αυτόματη, όπως η συσκευή",theme_light:"φωτεινή",theme_dark:"σκοτεινή",plannedList:"Προγραμματισμένες",plannedAsOf:"Δεν είχαν ξεκινήσει όταν ελέγχθηκε η πηγή, στις",plannedLater:"Τα αποτελέσματά τους προστίθενται σε επόμενο έλεγχο.",noResultsYetShort:"Χωρίς αποτελέσματα ακόμη",plannedHome:"Προγραμματισμένες διοργανώσεις",plannedAll:"Όλες οι προγραμματισμένες"});
Object.assign(dictionary.en,{kind_individual:"Individual tournament",kind_team_league:"Team · league table",kind_team_cup:"Team · knockout",kind_unchecked:"Not yet checked",onlyResults:"Only with results",matchesShort:"matches",playersShort:"players",eventList:"Competition list",noResultsYet:"Checked; no singles results",matchesTab:"Matches",winner:"Winner",played:"Played",eventsPlayed:"Competitions played",bySeason:"By season",scope_all:"All competitions",scope_individual:"Individual tournaments",scope_team:"Team competitions",regNo:"Reg.",showMatches:"Matches",allCategories:"All categories",sortBy:"Sort",sort_rank:"Sort: ranking position",sort_played:"Sort: most matches",sort_name:"Sort: name",anyRanking:"All players",move:"Change",snapYear:"Year",snapMonth:"Month",snapLatest:"Latest",playerList:"Player list",unranked:"No official ranking",noMatchesImported:"No imported matches",record:"Won–lost",planned:"Scheduled",plannedToday:"Scheduled for today",plannedPast:"Results awaited",themeChange:"Change appearance",themeNow:"now",theme_auto:"automatic, same as your device",theme_light:"light",theme_dark:"dark",plannedList:"Scheduled",plannedAsOf:"Not yet started when the source was checked on",plannedLater:"Their results are added at a later check.",noResultsYetShort:"No results yet",plannedHome:"Scheduled competitions",plannedAll:"All scheduled"});
Object.assign(dictionary.el,{chartTitle:"Βαθμοί κατάταξης στο χρόνο",chartTitleRank:"Θέση κατάταξης στο χρόνο",axisPoints:"Βαθμοί",axisRank:"Θέση",range_all:"Όλα",range_1y:"1Ε",range_6m:"6Μ",range_3m:"3Μ",snapshots:"Επίσημα στιγμιότυπα κατάταξης",snapshotsShown:"στιγμιότυπα στο διάστημα",chartNote:"Κάθε σημείο είναι μία δημοσιευμένη κατάταξη της ομοσπονδίας στο TTScore· δεν συμπληρώνονται ενδιάμεσοι μήνες."});
Object.assign(dictionary.en,{chartTitle:"Ranking points over time",chartTitleRank:"Ranking position over time",axisPoints:"Points",axisRank:"Position",range_all:"All",range_1y:"1Y",range_6m:"6M",range_3m:"3M",snapshots:"Official ranking snapshots",snapshotsShown:"snapshots in range",chartNote:"Each point is one published federation ranking on TTScore; months without a snapshot are not filled in."});
Object.assign(dictionary.el,{sharedPoints:"Ενιαίοι βαθμοί για όλες τις κατηγορίες του αθλητή"});
Object.assign(dictionary.en,{sharedPoints:"One points value across the player's categories"});
Object.assign(dictionary.el,{rankingHistoryReport:"Τεκμηρίωση ιστορικού κατατάξεων"});
Object.assign(dictionary.en,{rankingHistoryReport:"Ranking history provenance"});
Object.assign(dictionary.el,{searchAthlete:"Αναζήτηση αθλητή (όνομα ή ΑΜ)",rankingMatches:"εγγραφές κατάταξης για την αναζήτηση"});
Object.assign(dictionary.en,{searchAthlete:"Search athlete (name or reg. no.)",rankingMatches:"ranking entries match the search"});
Object.assign(dictionary.el,{topRanked:"Κορυφή της κατάταξης"});
Object.assign(dictionary.en,{topRanked:"Top of the rankings"});
Object.assign(dictionary.el,{inArchive:"Στο αρχείο",teamPlayers:"Αθλητές σε ομαδικούς αγώνες",clubNote:"Θέση, νίκες, ήττες, Disq και βαθμοί όπως τα δημοσιεύει το TTScore· οι ισόβαθμες ομάδες έχουν την ίδια θέση (=). «Στο αρχείο»: νίκες–ήττες στις συναντήσεις που έχουν εισαχθεί.",teamPlayersNote:"Ολοκληρωμένοι αγώνες απλού στις ομαδικές συναντήσεις του σωματείου που έχουν εισαχθεί."});
Object.assign(dictionary.en,{inArchive:"In archive",teamPlayers:"Players in team matches",clubNote:"Position, wins, losses, Disq and points as TTScore publishes them; teams level on points share a position (=). \"In archive\": won–lost in the fixtures that have been imported.",teamPlayersNote:"Completed singles in the club's imported team fixtures."});
Object.assign(dictionary.el,{pairsTitle:"Συμπαίκτες στο διπλό",pairMatch:"αγώνας",pairMatches:"αγώνες",pairsNote:"Κοινοί αγώνες διπλού στο αρχείο και οι νίκες–ήττες του ζευγαριού. Μόνο ταυτοποιημένα ζευγάρια: ένας αγώνας μετρά όταν έχουν ταυτοποιηθεί και οι τέσσερις αθλητές· τα διπλά που η πηγή δίνει μόνο ως ονόματα ζευγαριών δεν περιλαμβάνονται."});
Object.assign(dictionary.en,{pairsTitle:"Doubles partners",pairMatch:"match",pairMatches:"matches",pairsNote:"Matches played together in the archive and the pair's wins–defeats. Identified pairs only: a doubles match is counted when all four athletes are identified, so doubles the source records as pair labels alone are left out."});
Object.assign(dictionary.el,{insights:"Ανάλυση αγώνων",scoreLines:"Σκορ αγώνων",deciders:"Αγώνες που κρίθηκαν στο τελευταίο σετ",gamesRecord:"Σετ υπέρ–κατά",vsRanking:"Ανάλογα με τη θέση του αντιπάλου στην κατάταξη",oppHigher:"Αντίπαλος σε υψηλότερη θέση",oppLower:"Αντίπαλος σε χαμηλότερη θέση",oppLevel:"Αντίπαλος στην ίδια θέση",oppNone:"Χωρίς σύγκριση",vsRankingNote:"Θέσεις στην επίσημη κατάταξη που ίσχυε την ημέρα του αγώνα, δηλαδή στην πιο πρόσφατη δημοσιευμένη. «Χωρίς σύγκριση»: κάποιος από τους δύο δεν ήταν τότε στην ίδια κατάταξη.",bestWins:"Καλύτερες νίκες",bestWinsNote:"Νίκες απέναντι στους αντιπάλους με την υψηλότερη επίσημη θέση την ημέρα του αγώνα.",noRankedWins:"Καμία νίκη απέναντι σε αθλητή με επίσημη θέση την ημέρα του αγώνα.",topOpponents:"Συχνότεροι αντίπαλοι",opponentsShort:"αντίπαλοι"});
Object.assign(dictionary.en,{insights:"Match breakdown",scoreLines:"Score lines",deciders:"Matches that went to the final game",gamesRecord:"Games won–lost",vsRanking:"By the opponent's ranking position",oppHigher:"Opponent ranked higher",oppLower:"Opponent ranked lower",oppLevel:"Opponent in the same position",oppNone:"No comparison",vsRankingNote:"Positions in the official ranking in force on the match day, meaning the latest one published. \"No comparison\": one of the two was not in the same ranking list then.",bestWins:"Best wins",bestWinsNote:"Wins over the opponents who held the highest official position on the match day.",noRankedWins:"No wins over an opponent with an official position on the match day.",topOpponents:"Most-played opponents",opponentsShort:"opponents"});
Object.assign(dictionary.el,{standingsTab:"Βαθμολογία",team:"Ομάδα",disq:"Disq",teamsShort:"ομάδες",standingsReport:"Τεκμηρίωση βαθμολογιών",standingsNote:"Νίκες, ήττες, Disq και βαθμοί όπως τα δημοσιεύει το TTScore. Δεν υπολογίζονται από τις συναντήσεις του αρχείου και μπορεί να διαφέρουν από αυτές. Η πηγή δεν ορίζει σειρά στις ισοβαθμίες: οι ισόβαθμες ομάδες έχουν την ίδια θέση (=).",standingsEmpty:"Η πηγή δεν είχε δημοσιεύσει αποτελέσματα για αυτόν τον όμιλο.",retrieved:"Ανάκτηση από το TTScore",rankShort:"#",winsShort:"Ν",lossesShort:"Η",pointsShort:"Β"});
Object.assign(dictionary.en,{standingsTab:"Standings",team:"Team",disq:"Disq",teamsShort:"teams",standingsReport:"Standings provenance",standingsNote:"Wins, losses, Disq and points as TTScore publishes them. They are not calculated from the fixtures in this archive and can differ from them. The source gives no tie-break order, so teams level on points share a position (=).",standingsEmpty:"The source had published no results for this group.",retrieved:"Retrieved from TTScore",rankShort:"#",winsShort:"W",lossesShort:"L",pointsShort:"Pts"});
Object.assign(dictionary.el,{matrixTitle:"Πίνακας αποτελεσμάτων",matrixCorner:"Εντός ↓ · Εκτός →",matrixClubs:"σωματεία",matrixFixtures:"συναντήσεις",matrixCaption:"Κάθε γραμμή είναι το γηπεδούχο σωματείο και κάθε στήλη το φιλοξενούμενο· το κελί έχει το αποτέλεσμα κάθε μεταξύ τους συνάντησης στο αρχείο.",matrixNote:"Γραμμή: το σωματείο που η πηγή γράφει πρώτο (γηπεδούχος). Στήλη: ο αντίπαλός του, με τον αριθμό της γραμμής του. Με χρώμα οι νίκες του γηπεδούχου. Κάθε αποτέλεσμα ανοίγει τη σελίδα του ομίλου στο TTScore. Κενό κελί σημαίνει ότι το αρχείο δεν έχει τέτοια συνάντηση, όχι ότι δεν έγινε.",matrixSeveralNote:"Κελί με περισσότερα αποτελέσματα: το αρχείο έχει περισσότερες συναντήσεις των δύο σωματείων με τον ίδιο γηπεδούχο, για παράδειγμα από δεύτερη φάση ή επειδή ένα σωματείο έχει δύο ομάδες στον όμιλο (το αρχείο καταγράφει το σωματείο κάθε συνάντησης, όχι την ομάδα). Εμφανίζονται κατά ημερομηνία· η σειρά μέσα στην ίδια ημέρα δεν είναι γνωστή.",matrixTeamsNote:"Σωματείο με περισσότερες από μία ομάδες στον όμιλο έχει μία γραμμή και μία στήλη: το αρχείο καταγράφει το σωματείο κάθε συνάντησης, όχι την ομάδα, γι' αυτό τα αποτελέσματα και η φόρμα των ομάδων του εμφανίζονται μαζί, κατά ημερομηνία· η σειρά μέσα στην ίδια ημέρα δεν είναι γνωστή.",matrixFormCaption:"Φόρμα: οι πιο πρόσφατες αγωνιστικές ημέρες κάθε σωματείου στον όμιλο.",matrixFormHead:"Πιο πρόσφατες αγωνιστικές ημέρες στον όμιλο · η νεότερη πρώτη",matrixFormNote:"Φόρμα: Ν νίκη · Ι ισοπαλία · Η ήττα. Η πηγή δίνει την ημερομηνία κάθε συνάντησης αλλά όχι την ώρα, γι' αυτό η φόρμα μετρά ολόκληρες ημέρες: ημέρα με περισσότερες συναντήσεις δείχνει πόσες κερδήθηκαν, πόσες έληξαν ισόπαλες και πόσες χάθηκαν. Μετρούν μόνο οι συναντήσεις του ομίλου που υπάρχουν στο αρχείο.",matrixW:"Ν",matrixD:"Ι",matrixL:"Η",matrixWon:"νίκη",matrixWonMany:"νίκες",matrixDrawn:"ισοπαλία",matrixDrawnMany:"ισοπαλίες",matrixLost:"ήττα",matrixLostMany:"ήττες"});
Object.assign(dictionary.en,{matrixTitle:"Results grid",matrixCorner:"Home ↓ · Away →",matrixClubs:"clubs",matrixFixtures:"fixtures",matrixCaption:"Each row is the home club and each column the away club; the cell holds the result of every fixture between them in the archive.",matrixNote:"Row: the club the source names first (home). Column: its opponent, under the number of that club's row. Home wins are tinted. Each score opens the group's page on TTScore. An empty cell means the archive holds no such fixture, not that it was not played.",matrixSeveralNote:"A cell with several scores: the archive holds several fixtures of the two clubs with the same club at home, from a second phase for example, or because a club has two teams in the group (the archive records the club of each fixture, not the team). They are listed by date; the order within one day is not known.",matrixTeamsNote:"A club with more than one team in the group has one row and one column: the archive records the club of each fixture, not the team, so its teams' results and form are shown together, by date; the order within one day is not known.",matrixFormCaption:"Form: each club's most recent fixture days in the group.",matrixFormHead:"Most recent fixture days in the group · newest first",matrixFormNote:"Form: W won · D drawn · L lost. The source gives each fixture's date but not its time, so form is counted in whole days: a day with several fixtures shows how many were won, drawn and lost. Only this group's fixtures in the archive are counted.",matrixW:"W",matrixD:"D",matrixL:"L",matrixWon:"win",matrixWonMany:"wins",matrixDrawn:"draw",matrixDrawnMany:"draws",matrixLost:"defeat",matrixLostMany:"defeats"});
Object.assign(dictionary.el,{change:"Αλλαγή",nameOrReg:"όνομα ή ΑΜ",h2hHint:"Γράψτε όνομα ή αριθμό μητρώου και επιλέξτε αθλητή. Η διεύθυνση της σελίδας κρατά τη σύγκριση, ώστε να μπορείτε να τη μοιραστείτε.",h2hPickOther:"Επιλέξτε και τον δεύτερο αθλητή.",reportIssue:"Διόρθωση ή αφαίρεση στοιχείων",corrections:"Διορθώσεις και αφαίρεση στοιχείων",correctionsText:"Αν ένα αποτέλεσμα, ένα όνομα ή ένα σωματείο είναι λάθος, ή αν θέλετε να αφαιρεθούν στοιχεία που σας αφορούν, στείλτε αναφορά. Οι διορθώσεις τεκμηριώνονται και τα αιτήματα αφαίρεσης γίνονται σεβαστά.",correctionsPublic:"Η αναφορά είναι δημόσια στο GitHub: μη γράφετε περισσότερα προσωπικά στοιχεία από όσα χρειάζονται.",identityFixes:"ελεγμένες διορθώσεις ταυτότητας, όπου η πηγή είχε καταγράψει τον ίδιο αθλητή ή το ίδιο σωματείο με δύο τρόπους",identityReport:"Διορθώσεις ταυτότητας",includesRecorded:"Περιλαμβάνει αγώνες που η πηγή κατέγραψε ως",noRegNo:"χωρίς αριθμό μητρώου",alsoWritten:"Στην πηγή και ως",homeTitle:"Ελληνική Επιτραπέζια Αντισφαίριση"});
Object.assign(dictionary.en,{change:"Change",nameOrReg:"name or reg. no.",h2hHint:"Type a name or registration number and pick an athlete. The page address keeps the comparison, so you can share it.",h2hPickOther:"Pick the second athlete as well.",reportIssue:"Correct or remove a record",corrections:"Corrections and removal",correctionsText:"If a result, a name or a club is wrong, or you want records about you removed, send a report. Corrections are documented and removal requests are honoured.",correctionsPublic:"Reports are public on GitHub: include no more personal detail than needed.",identityFixes:"reviewed identity corrections, where the source had recorded one athlete or one club in two ways",identityReport:"Identity corrections",includesRecorded:"Includes matches the source recorded as",noRegNo:"no registration number",alsoWritten:"Also written in the source as",homeTitle:"Greek table tennis results"});
Object.assign(dictionary.el,{freshResults:"Αποτελέσματα έως",freshChecked:"έλεγχος πηγής",freshRankings:"κατάταξη",refreshChecked:"διοργανώσεις σε εξέλιξη ή νέες ελέγχθηκαν στην τελευταία ανανέωση"});
Object.assign(dictionary.en,{freshResults:"Results through",freshChecked:"source checked",freshRankings:"ranking of",refreshChecked:"competitions in progress or new checked in the latest refresh"});
Object.assign(dictionary.el,{feedback:"Σχόλια",fbTitle:"Πώς να γίνει καλύτερο το αρχείο;",fbIntro:"Γράψτε τι λείπει, τι δεν δουλεύει ή τι σας δυσκόλεψε. Κάθε μήνυμα διαβάζεται.",fbTopic:"Θέμα",fbTopic_idea:"Ιδέα ή πρόταση",fbTopic_broken:"Κάτι δεν λειτουργεί",fbTopic_unclear:"Κάτι είναι δυσνόητο ή δύσκολο να βρεθεί",fbTopic_other:"Κάτι άλλο",fbMessage:"Το μήνυμά σας",fbEmail:"Email για απάντηση",fbOptional:"προαιρετικό",fbEmailNote:"Χρησιμοποιείται μόνο για απάντηση στο μήνυμά σας.",fbSend:"Αποστολή",fbSending:"Αποστολή…",fbCorrections:"Για λάθος αποτέλεσμα ή αίτημα αφαίρεσης στοιχείων:",fbEmpty:"Γράψτε ένα μήνυμα πριν από την αποστολή.",fbBadEmail:"Η διεύθυνση email δεν φαίνεται σωστή. Διορθώστε την ή αφήστε το πεδίο κενό.",fbFailed:"Το μήνυμα δεν στάλθηκε. Ελέγξτε τη σύνδεσή σας και δοκιμάστε ξανά· το κείμενό σας δεν χάθηκε.",fbThanks:"Ευχαριστούμε, το μήνυμα στάλθηκε.",fbThanksText:"Αν αφήσατε email, η απάντηση θα έρθει εκεί.",fbAgain:"Νέο μήνυμα",fbAbout:"Έχετε μια ιδέα για το αρχείο ή βρήκατε κάτι που δεν δουλεύει;",fbOpen:"Στείλτε σχόλια"});
Object.assign(dictionary.en,{feedback:"Feedback",fbTitle:"How can the archive be better?",fbIntro:"Say what is missing, what does not work or what was hard to find. Every message is read.",fbTopic:"Topic",fbTopic_idea:"Idea or suggestion",fbTopic_broken:"Something does not work",fbTopic_unclear:"Something is unclear or hard to find",fbTopic_other:"Something else",fbMessage:"Your message",fbEmail:"Email for a reply",fbOptional:"optional",fbEmailNote:"Used only to reply to your message.",fbSend:"Send feedback",fbSending:"Sending…",fbCorrections:"For a wrong result or a removal request:",fbEmpty:"Write a message before sending.",fbBadEmail:"The email address does not look right. Correct it or leave the field empty.",fbFailed:"The message was not sent. Check your connection and try again; your text is still here.",fbThanks:"Thank you, your message was sent.",fbThanksText:"If you left an email address, the reply will come there.",fbAgain:"Send another",fbAbout:"Have an idea for the archive, or found something that does not work?",fbOpen:"Send feedback"});
Object.assign(dictionary.el,{digestTitle:"Η τελευταία αγωνιστική εβδομάδα",digestMatch:"αγώνας απλού",digestMatches:"αγώνες απλού",digestEvent:"διοργάνωση",digestEvents:"διοργανώσεις",digestPlayers:"αθλητές",digestNote:"Οι επτά ημέρες έως τον νεότερο αγώνα απλού του αρχείου.",digestBest:"Νίκες απέναντι σε υψηλότερη θέση",digestBeat:"νίκησε το",digestBestNote:"Θέσεις στην επίσημη κατάταξη που ίσχυε την ημέρα του αγώνα. Οι δύο καλύτερες νίκες κάθε λίστας, με σειρά τη θέση του αντιπάλου· κανένας αθλητής και κανένας αντίπαλος δύο φορές.",digestClose:"Οι πιο αμφίρροπες αναμετρήσεις",digestCloseNote:"Αγώνες που κρίθηκαν στο τελευταίο σετ, με σειρά τους πόντους του σετ αυτού.",digestMost:"Περισσότερες νίκες",digestGames:"σετ",digestMostNote:"Με σειρά νίκες, ήττες, διαφορά σετ και διαφορά πόντων.",rankClimbers:"Μεγαλύτερη άνοδος στις 100 πρώτες θέσεις"});
Object.assign(dictionary.en,{digestTitle:"Latest week of play",digestMatch:"singles match",digestMatches:"singles matches",digestEvent:"competition",digestEvents:"competitions",digestPlayers:"athletes",digestNote:"The seven days up to the newest singles match in the archive.",digestBest:"Wins over a higher-ranked opponent",digestBeat:"beat",digestBestNote:"Positions in the official ranking in force on the match day. The two best wins of each list, ordered by the opponent's position; no athlete and no opponent twice.",digestClose:"Closest matches",digestCloseNote:"Matches that went to the final game, ordered by the points that game ran to.",digestMost:"Most wins",digestGames:"games",digestMostNote:"Ordered by wins, losses, games difference and points difference.",rankClimbers:"Biggest climbers in the top 100"});
Object.assign(dictionary.el,{formTitle:"Φόρμα",formLatest:"Πιο πρόσφατες αγωνιστικές ημέρες · νίκες–ήττες της καθεμιάς",formRecord:"Σύνολο σε αυτές τις ημέρες",formRunLatest:"Ημέρες στη σειρά χωρίς ήττα, έως τον τελευταίο αγώνα",formRunBest:"Περισσότερες ημέρες στη σειρά χωρίς ήττα στο αρχείο",formRunBestLatest:"Περισσότερες ημέρες στη σειρά χωρίς ήττα στο αρχείο, έως τον τελευταίο αγώνα",formDay:"ημέρα",formDays:"ημέρες",formWins:"νίκες",formNote:"Η πηγή δίνει την ημερομηνία κάθε αγώνα αλλά όχι την ώρα, γι' αυτό η φόρμα μετρά ολόκληρες αγωνιστικές ημέρες: μια ημέρα με ήττα διακόπτει τη σειρά, ό,τι κι αν κερδήθηκε εκείνη την ημέρα."});
Object.assign(dictionary.en,{formTitle:"Form",formLatest:"Most recent match days · wins–losses on each",formRecord:"Record over these days",formRunLatest:"Match days in a row without a defeat, up to the latest match",formRunBest:"Most match days in a row without a defeat in the archive",formRunBestLatest:"Most match days in a row without a defeat in the archive, up to the latest match",formDay:"day",formDays:"days",formWins:"wins",formNote:"The source gives each match's date but not its time, so form is counted in whole match days: a day with a defeat ends a run, whatever else was won that day."});
Object.assign(dictionary.el,{showAll:'Εμφάνιση όλων'});
Object.assign(dictionary.en,{showAll:'Show all'});
Object.assign(dictionary.el,{journeyTitle:"Διαδρομή στο αρχείο",journeyFirst:"Παλαιότερες εγγραφές στο αρχείο",journeyFirstList:"Πρώτη λίστα κατάταξης",journeyFirstSingle:"Πρώτος αγώνας απλού",journeyFirstDouble:"Πρώτος αγώνας διπλού",journeyArchiveStart:"η παλαιότερη λίστα του αρχείου",journeyCategories:"Κατηγορίες στις λίστες κατάταξης",journeyList:"λίστα",journeyLists:"λίστες",journeyClubs:"Καταγράφεται με",journeySheets:"φύλλα αγώνα",journeyMatchDay:"αγωνιστική ημέρα",journeyMatchDays:"αγωνιστικές ημέρες",journeyRankClub:"νεότερη λίστα κατάταξης",journeyMilestones:"Ορόσημα στο αρχείο",journeyNthMatch:"{n}ός αγώνας απλού",journeyNthWin:"{n}ή νίκη στο απλό",journeyNote:"Το αρχείο δεν είναι πλήρες: «πρώτος» σημαίνει η παλαιότερη εγγραφή που υπάρχει εδώ, όχι η πρώτη εμφάνιση του αθλητή. Μετρά ολόκληρο το αρχείο, όποια επιλογή κι αν ισχύει παρακάτω.",journeyClubNote:"Τα σωματεία είναι όπως αναγράφονται στα φύλλα αγώνα κάθε περιόδου: παρατηρήσεις, όχι μητρώο μελών. Οι παλαιότερες λίστες κατάταξης συλλέχθηκαν αργότερα, με το σωματείο που έδειχνε τότε η πηγή, γι' αυτό μόνο τα φύλλα αγώνα χρονολογούν σωματείο.",journeyMarkNote:"Ένα ορόσημο χρονολογείται με την αγωνιστική του ημέρα: η πηγή δίνει ημερομηνίες, όχι ώρες."});
Object.assign(dictionary.en,{journeyTitle:"Journey in the archive",journeyFirst:"Earliest records in the archive",journeyFirstList:"First ranking list",journeyFirstSingle:"First singles match",journeyFirstDouble:"First doubles match",journeyArchiveStart:"the archive's earliest list",journeyCategories:"Categories on the ranking lists",journeyList:"list",journeyLists:"lists",journeyClubs:"Listed with",journeySheets:"match sheets",journeyMatchDay:"match day",journeyMatchDays:"match days",journeyRankClub:"newest ranking list",journeyMilestones:"Milestones in the archive",journeyNthMatch:"{n}th singles match",journeyNthWin:"{n}th singles win",journeyNote:"The archive is incomplete: \"first\" means the earliest record held here, not the athlete's first appearance. The whole archive is counted, whatever is selected below.",journeyClubNote:"Clubs are as written on each season's match sheets: observations, not a membership record. Past ranking lists were collected later, with the club the source showed then, so only match sheets date a club.",journeyMarkNote:"A milestone is dated by its match day: the source gives dates, not times."});
// What a club label rests on. An athlete's club is read from a ranking list, and the source shows a
// list with the club it holds for the athlete when the list is asked for, so the list's date does
// not date the club. These texts say so wherever the label stands beside a date or a season.
Object.assign(dictionary.el,{clubFromList:"λίστα κατάταξης {date}",clubLabelNote:"Το σωματείο είναι αυτό που έδειχνε η πηγή σε αυτή τη λίστα όταν συλλέχθηκε· δεν είναι μητρώο μελών.",listedAthletes:"Αθλητές με αυτό το σωματείο στις λίστες κατάταξης",listedAthletesNote:"Το σωματείο που έδειχνε η πηγή για κάθε αθλητή σε λίστα κατάταξης όταν αυτή συλλέχθηκε (τη λίστα ονομάζει το προφίλ του). Δεν είναι μητρώο μελών.",listedAthletesSeason:"Οι αθλητές εδώ είναι οι ίδιοι για κάθε περίοδο που επιλέγεται παραπάνω· ποιοι αγωνίστηκαν για το σωματείο σε μια περίοδο δείχνει, από τα φύλλα αγώνα, η ενότητα «{section}».",listedAthletesSeasonOnly:"Οι αθλητές εδώ είναι οι ίδιοι για κάθε περίοδο που επιλέγεται παραπάνω.",pastListClubNote:"Τα σωματεία σε παλαιότερη λίστα είναι αυτά που έδειχνε η πηγή όταν συλλέχθηκε η λίστα, μετά την ημερομηνία της: δεν λένε σε ποιο σωματείο ήταν ο αθλητής εκείνη την ημερομηνία. Σωματεία ανά περίοδο, από τα φύλλα αγώνα, δίνει το προφίλ κάθε αθλητή."});
Object.assign(dictionary.en,{clubFromList:"ranking list of {date}",clubLabelNote:"The club is the one the source showed on that list when it was collected; it is not a membership record.",listedAthletes:"Athletes listed with this club on ranking lists",listedAthletesNote:"The club the source showed for each athlete on a ranking list when that list was collected (the profile names the list). Not a membership record.",listedAthletesSeason:"The athletes here are the same for every season chosen above; who played for the club in a season is under \"{section}\", from match sheets.",listedAthletesSeasonOnly:"The athletes here are the same for every season chosen above.",pastListClubNote:"Clubs on a past list are the ones the source showed when the list was collected, after its date: they do not say which club an athlete was with on that date. Each athlete's profile lists clubs by season, from match sheets."});
Object.assign(dictionary.el,{follow:"Ακολούθηση",following:"Ακολουθείτε",followHint:"Όσους ακολουθείτε εμφανίζονται στην αρχική σελίδα. Η λίστα φυλάσσεται μόνο σε αυτόν τον browser.",followStop:"Διακοπή παρακολούθησης:",followNoResults:"Χωρίς αποτελέσματα στο αρχείο",followPlayersNote:"Νίκες–ήττες σε αγώνες απλού την πιο πρόσφατη αγωνιστική ημέρα του αθλητή, και η θέση του στην τελευταία επίσημη κατάταξη.",followClubsNote:"Νίκες–ήττες σε ομαδικές συναντήσεις την πιο πρόσφατη ημέρα που αγωνίστηκε το σωματείο.",followKept:"Η λίστα φυλάσσεται μόνο σε αυτόν τον browser και δεν αποστέλλεται πουθενά. Αλλάζει με το αστέρι στη σελίδα κάθε αθλητή ή σωματείου.",followAll:"Εμφάνιση όλων",followFewer:"Εμφάνιση λιγότερων",followDraws:"ισοπαλίες"});
Object.assign(dictionary.en,{follow:"Follow",following:"Following",followHint:"Those you follow appear on the home page. The list is kept in this browser only.",followStop:"Stop following",followNoResults:"No results in the archive",followPlayersNote:"Wins–defeats in singles on the athlete's most recent match day, and the position in the latest official ranking.",followClubsNote:"Wins–defeats in team fixtures on the most recent day the club played.",followKept:"The list is kept in this browser only and is sent nowhere. Change it with the star on any athlete's or club's page.",followAll:"Show all",followFewer:"Show fewer",followDraws:"drawn"});
Object.assign(dictionary.el,{curveTitle:"Σύγκριση κατάταξης",curveIntro:"Η επίσημη κατάταξη έως πέντε αθλητών σε ένα διάγραμμα. Η διεύθυνση της σελίδας κρατά τη σύγκριση, ώστε να μπορείτε να τη μοιραστείτε.",curveAdd:"Προσθήκη αθλητή",curveRemove:"Αφαίρεση:",curveOne:"Προσθέστε έναν ακόμη αθλητή για σύγκριση.",curveFull:"Έως πέντε αθλητές· αφαιρέστε έναν για να προσθέσετε άλλον.",curveOpen:"Σύγκριση κατάταξης με άλλους αθλητές",curveOpenBoth:"Η κατάταξη των δύο στον χρόνο",curveToH2h:"Οι μεταξύ τους αγώνες",curveMeasure:"Τι δείχνει το διάγραμμα",curvePositionIn:"Θέση στη λίστα:",curveLists:"Λίστες και θέση",curveLatest:"Πιο πρόσφατα",curveBest:"Περισσότεροι βαθμοί στο αρχείο",curveBestRank:"Καλύτερη θέση στο αρχείο",curveNoRank:"Χωρίς επίσημη κατάταξη στο αρχείο",curveNotInList:"Δεν βρέθηκε σε αυτή τη λίστα στο αρχείο",curveLoading:"Φόρτωση ιστορικού κατάταξης…",curveFailed:"Δεν ήταν δυνατή η φόρτωση του ιστορικού κατάταξης. Ανανεώστε τη σελίδα για νέα προσπάθεια.",curveReload:"Ανανέωση σελίδας",curveGapNote:"Η γραμμή ενώνει μόνο διαδοχικές δημοσιευμένες λίστες· όπου ο αθλητής λείπει από μια λίστα, η γραμμή διακόπτεται.",curvePointsNote:"Κάθε αθλητής έχει μία τιμή βαθμών ανά ημερομηνία, κοινή για όλες τις λίστες του.",curveNoCommon:"Καμία λίστα του αρχείου δεν περιλαμβάνει όλους αυτούς τους αθλητές· οι βαθμοί τους ανήκουν σε διαφορετικές λίστες.",curveValues:"Όλες οι τιμές σε πίνακα",curveNotListed:"εκτός λίστας",curveAlt:"Γραμμικό διάγραμμα. Οι ίδιες τιμές δίνονται στους πίνακες που ακολουθούν."});
Object.assign(dictionary.en,{curveTitle:"Ranking curves",curveIntro:"The official ranking of up to five athletes on one chart. The page address keeps the comparison, so you can share it.",curveAdd:"Add an athlete",curveRemove:"Remove",curveOne:"Add another athlete to compare.",curveFull:"Up to five athletes; remove one to add another.",curveOpen:"Compare rankings with other athletes",curveOpenBoth:"The ranking of both over time",curveToH2h:"Their head to head",curveMeasure:"What the chart shows",curvePositionIn:"Position in the list:",curveLists:"Lists and position",curveLatest:"Latest",curveBest:"Most points in the archive",curveBestRank:"Best position in the archive",curveNoRank:"No official ranking in the archive",curveNotInList:"Not found in this list in the archive",curveLoading:"Loading ranking history…",curveFailed:"Ranking history could not be loaded. Reload the page to try again.",curveReload:"Reload page",curveGapNote:"A line joins consecutive published lists only; where an athlete is missing from a list, the line stops.",curvePointsNote:"Each athlete has one points value per date, shared by all their lists.",curveNoCommon:"No list in the archive holds all of these athletes; their points belong to different lists.",curveValues:"All values as a table",curveNotListed:"not listed",curveAlt:"Line chart. The same values are in the tables that follow."});
Object.assign(dictionary.el,{records:"Ρεκόρ",recordsIntro:"Τα περισσότερα και τα καλύτερα του αρχείου: στους ολοκληρωμένους αγώνες απλού, στις επίσημες λίστες κατάταξης και στις βαθμολογίες των πρωταθλημάτων. Το αρχείο δεν περιέχει κάθε αγώνα που έχει γίνει: κάθε λίστα δείχνει ό,τι υπάρχει στο αρχείο και τίποτα περισσότερο.",rec_wins:"Περισσότερες νίκες απλού σε μία αγωνιστική περίοδο",recWinsSeason:"Περισσότερες νίκες απλού στην περίοδο",rec_wins_note:"Νίκες σε ολοκληρωμένους αγώνες απλού σε κάθε διοργάνωση της περιόδου που έχει εισαχθεί, ατομική ή ομαδική.",rec_runs:"Περισσότερες αγωνιστικές ημέρες στη σειρά χωρίς ήττα",rec_runs_note:"Η μεγαλύτερη σειρά κάθε αθλητή, όπως στο προφίλ του. Η πηγή δίνει την ημερομηνία κάθε αγώνα αλλά όχι την ώρα, γι' αυτό η σειρά μετρά ολόκληρες αγωνιστικές ημέρες: μια ημέρα με ήττα τη διακόπτει, ό,τι κι αν κερδήθηκε εκείνη την ημέρα. Μετρούν μόνο οι αγώνες που υπάρχουν στο αρχείο.",rec_deciders:"Περισσότερες νίκες σε αγώνες που κρίθηκαν στο τελευταίο σετ",rec_deciders_note:"Αγώνες που έφτασαν ως το τελευταίο σετ: 3–2 στα τρία νικηφόρα σετ, 4–3 στα τέσσερα.",rec_comebacks:"Περισσότερες νίκες από 0–2 σετ",rec_comebacks_note:"Αγώνες στα τρία νικηφόρα σετ που κερδήθηκαν 3–2 ενώ είχαν χαθεί τα δύο πρώτα σετ.",recWin:"νίκη",recWinsMany:"νίκες",recRunsElsewhere:"Μια σειρά ημερών χωρίς ήττα μπορεί να εκτείνεται σε περισσότερες από μία περιόδους, και η πρώτη θέση μετριέται στις λίστες κατάταξης, που δεν ακολουθούν τις περιόδους, γι' αυτό οι σειρές και η πρώτη θέση εμφανίζονται μόνο για ολόκληρο το αρχείο:",recordsNote:"Όσοι ισοβαθμούν σε ένα ρεκόρ μοιράζονται τη θέση (=). Μια ισοβαθμία εμφανίζεται ολόκληρη ή καθόλου, γι' αυτό μια λίστα μπορεί να τελειώνει πριν ή μετά τη δέκατη γραμμή.",recordsEmpty:"Από τα αποτελέσματα που έχουν εισαχθεί δεν προκύπτει ακόμη κανένα ρεκόρ."});
Object.assign(dictionary.en,{records:"Records",recordsIntro:"The best and the most in the archive: in its completed singles, the official ranking lists and the league tables. The archive does not hold every match ever played, so a list says what is in the archive and no more.",rec_wins:"Most singles wins in a season",recWinsSeason:"Most singles wins in the season",rec_wins_note:"Wins in completed singles in every imported competition of the season, individual and team alike.",rec_runs:"Most match days in a row without a defeat",rec_runs_note:"Each athlete's longest run, as on their profile. The source gives each match's date but not its time, so a run is counted in whole match days: a day with a defeat ends it, whatever else was won that day. Only the matches in the archive count.",rec_deciders:"Most wins in matches that went to the final game",rec_deciders_note:"Matches that ran their full length: 3–2 in a best of five, 4–3 in a best of seven.",rec_comebacks:"Most wins from 0–2 down",rec_comebacks_note:"Best-of-five matches won 3–2 after losing the first two games.",recWin:"win",recWinsMany:"wins",recRunsElsewhere:"A run of match days without a defeat can span seasons, and a reign at number one is counted on the ranking lists, which do not follow the seasons, so runs and reigns are listed only for the whole archive:",recordsNote:"Those level on a record share its place (=). A tie is shown whole or not at all, so a list can end before or after its tenth row.",recordsEmpty:"No record can be listed from the results imported so far."});
Object.assign(dictionary.el,{rec_career:"Περισσότερες νίκες απλού στο αρχείο",rec_career_note:"Όλες οι νίκες σε ολοκληρωμένους αγώνες απλού, από όλες τις περιόδους και τις διοργανώσεις μαζί. Μετρούν μόνο οι αγώνες που υπάρχουν στο αρχείο.",rec_perfect:"Αγωνιστικές περίοδοι χωρίς ήττα στο απλό",recPerfectSeason:"Χωρίς ήττα στο απλό στην περίοδο",recPerfectSoFar:"Χωρίς ήττα στο απλό στην περίοδο ως τώρα",rec_perfect_note:"Αθλητές που κέρδισαν κάθε ολοκληρωμένο αγώνα απλού που έπαιξαν σε μία αγωνιστική περίοδο, σε όλες τις διοργανώσεις της που έχουν εισαχθεί, με τουλάχιστον 10 νίκες. Ένας αγώνας που το αρχείο δεν έχει ως ολοκληρωμένο δεν μετρά. Η νεότερη περίοδος του αρχείου μπορεί να είναι ακόμη σε εξέλιξη, γι' αυτό σημειώνεται «ως τώρα».",recSoFar:"ως τώρα"});
Object.assign(dictionary.en,{rec_career:"Most singles wins in the archive",rec_career_note:"Every win in completed singles, all seasons and competitions together. Only the matches in the archive count.",rec_perfect:"Seasons without a defeat in singles",recPerfectSeason:"Without a defeat in singles in the season",recPerfectSoFar:"Without a defeat in singles in the season so far",rec_perfect_note:"Athletes who won every completed singles match they played in a season, across its imported competitions, with at least 10 wins. A match the archive does not hold as completed is not counted. The archive's newest season may still be in play, so it is marked so far.",recSoFar:"so far"});
Object.assign(dictionary.el,{rec_reigns:"Περισσότερες λίστες κατάταξης στη σειρά στην πρώτη θέση",rec_reigns_note:"Διαδοχικές επίσημες λίστες κατάταξης μιας κατηγορίας με τον ίδιο αθλητή στην πρώτη θέση, όπως στις Κατατάξεις. Οι λίστες δεν βγαίνουν σε τακτά διαστήματα, γι' αυτό η σειρά μετριέται σε λίστες και όχι σε εβδομάδες ή μήνες. Κάθε αθλητής εμφανίζεται μία φορά σε κάθε κατηγορία, με τη μεγαλύτερη σειρά του σε αυτήν· οι ηλικιακές κατηγορίες είναι όψεις της ίδιας κατάταξης, γι' αυτό ένας αθλητής μπορεί να είναι πρώτος σε περισσότερες από μία. Η νεότερη λίστα κάθε κατηγορίας μπορεί ακόμη να αλλάξει στην πηγή. Το σωματείο είναι αυτό της νεότερης λίστας του αθλητή, όπως σε όλο τον ιστότοπο· δεν δείχνει με ποιο σωματείο ήταν στη διάρκεια της σειράς.",recList:"λίστα",recLists:"λίστες",recReignOn:"στην πρώτη θέση και στη νεότερη λίστα"});
Object.assign(dictionary.en,{rec_reigns:"Most ranking lists in a row at number one",rec_reigns_note:"Consecutive official ranking lists of one category with the same athlete first, as on the Rankings page. The lists do not come out at regular intervals, so a run is counted in lists, not in weeks or months. Each athlete appears once in each category, with their longest run there; the age categories are views of one ranking, so an athlete can be first in more than one. A category's newest list can still change at the source. The club is the one on the athlete's newest list, as across the site; it does not say which club they were with during the run.",recList:"list",recLists:"lists",recReignOn:"still first on the newest list"});
Object.assign(dictionary.el,{rec_unbeaten_teams:"Αήττητες πορείες σε πρωτάθλημα",rec_unbeaten_teams_note:"Ομάδες που ολοκλήρωσαν έναν όμιλο πρωταθλήματος χωρίς ήττα, με τις περισσότερες νίκες πρώτες. Νίκες–ήττες όπως τις δημοσιεύει το TTScore στη βαθμολογία, για ομίλους διοργανώσεων που είχαν τελειώσει όταν διαβάστηκε η βαθμολογία. Μια ομάδα εμφανίζεται μόνο όταν οι συναντήσεις του ομίλου στο αρχείο δίνουν τις ίδιες νίκες· μια ομάδα με Disq δεν εμφανίζεται."});
Object.assign(dictionary.en,{rec_unbeaten_teams:"Unbeaten league campaigns",rec_unbeaten_teams_note:"Teams that completed a league group without a defeat, most wins first. Wins–defeats as TTScore publishes them in the standings, for groups of competitions that had ended when the standings were read. A team is listed only where the group's fixtures in the archive give the same wins; a team with a Disq is not listed."});
Object.assign(dictionary.el,{numTitle:"Το αρχείο σε αριθμούς",numTitleSeason:"Η περίοδος σε αριθμούς",numGames:"Σετ",numPoints:"Πόντοι",numPerGame:"{n} ανά σετ",numPastTen:"Σετ πέρα από το 10–10",numGamesCount:"{n} σετ",numBestOfFive:"Αγώνες στα τρία νικηφόρα σετ",numMatchesCount:"{n} αγώνες",numFromTwoDown:"Ανατροπές από 0–2",numFromTwoDownOf:"{n} από {of} αγώνες στα τρία νικηφόρα σετ με 2–0",numNote:"Μετρήθηκαν οι ολοκληρωμένοι αγώνες απλού του αρχείου και τα σκορ των σετ τους, όχι κάθε αγώνας που έχει γίνει. Ένα σκορ σετ που δεν στέκει, όπως ένα σετ πάνω από 50 πόντους (λάθος πληκτρολόγησης στην πηγή), δεν μετράει στα σετ και στους πόντους· ο αγώνας του μετράει για το αποτέλεσμά του."});
Object.assign(dictionary.en,{numTitle:"The archive in numbers",numTitleSeason:"The season in numbers",numGames:"Games",numPoints:"Points",numPerGame:"{n} a game",numPastTen:"Games past 10–10",numGamesCount:"{n} games",numBestOfFive:"Best-of-five matches",numMatchesCount:"{n} matches",numFromTwoDown:"Turned around from 0–2",numFromTwoDownOf:"{n} of {of} best-of-five matches at 2–0",numNote:"Counted over the archive's completed singles and their game scores, not every match ever played. A game score that cannot stand, such as a game above 50 points (a typing error at the source), is left out of the games and points; its match still counts for its result."});
Object.assign(dictionary.el,{winnersTitle:"Νικητές ανά κατηγορία",winnersNote:"Από τα αποτελέσματα του αρχείου, όχι από ανακοίνωση της πηγής: νικητής είναι ο μόνος αθλητής χωρίς ήττα στο νοκ άουτ της κατηγορίας, με τουλάχιστον δύο νίκες εκεί. Όπου τα αποτελέσματα δεν αρκούν, δεν ονομάζεται νικητής.",titlesTitle:"Πρώτες θέσεις σε ατομικά τουρνουά",titlesNote:"Όσες προκύπτουν με βεβαιότητα από τα αποτελέσματα του αρχείου: ο μόνος αθλητής χωρίς ήττα στο νοκ άουτ μιας κατηγορίας. Μπορεί να υπάρχουν κι άλλες.",clubTitlesTitle:"Πρώτες θέσεις αθλητών σε ατομικά τουρνουά",clubTitlesNote:"Με τον σύλλογο που έγραφαν τα φύλλα αγώνα της διοργάνωσης. Μόνο όσες προκύπτουν με βεβαιότητα από τα αποτελέσματα του αρχείου.",rec_titles:"Περισσότερες πρώτες θέσεις σε ατομικά τουρνουά",rec_titles_note:"Κάθε κατηγορία μιας διοργάνωσης μετρά χωριστά. Μετρούν όσες προκύπτουν με βεβαιότητα από τα αποτελέσματα του αρχείου: ο μόνος αθλητής χωρίς ήττα στο νοκ άουτ της κατηγορίας, με τουλάχιστον δύο νίκες εκεί.",recTitle:"πρώτη θέση",recTitles:"πρώτες θέσεις"});
Object.assign(dictionary.en,{winnersTitle:"Winners by category",winnersNote:"Worked out from the archive's results, not taken from an announcement by the source: the winner is the only athlete without a defeat in the category's knockout, with at least two wins there. Where the results are not enough, no winner is named.",titlesTitle:"Tournament titles",titlesNote:"Those the archive's results show beyond doubt: the only athlete without a defeat in a category's knockout. There may be more.",clubTitlesTitle:"Tournament titles by its athletes",clubTitlesNote:"Under the club named on that competition's match sheets. Only those the archive's results show beyond doubt.",rec_titles:"Most tournament titles",rec_titles_note:"Each category of a competition counts on its own. Only titles the archive's results show beyond doubt are counted: the only athlete without a defeat in the category's knockout, with at least two wins there.",recTitle:"title",recTitles:"titles"});
Object.assign(dictionary.el,{searchOpen:"Αναζήτηση στο αρχείο",searchClose:"Κλείσιμο αναζήτησης"});
Object.assign(dictionary.en,{searchOpen:"Search the archive",searchClose:"Close search"});
Object.assign(dictionary.el,{jumpLabel:"Ενότητες της σελίδας",jumpRanking:"Κατάταξη",jumpJourney:"Διαδρομή",jumpTitles:"Πρώτες θέσεις",jumpInsights:"Ανάλυση",jumpSeasons:"Ανά περίοδο",jumpEvents:"Διοργανώσεις",jumpHistory:"Αγώνες",jumpDoubles:"Διπλά",showPageRows:"Όλοι οι αγώνες της σελίδας"});
Object.assign(dictionary.en,{jumpLabel:"Sections of the page",jumpRanking:"Ranking",jumpJourney:"Journey",jumpTitles:"Titles",jumpInsights:"Breakdown",jumpSeasons:"By season",jumpEvents:"Competitions",jumpHistory:"Matches",jumpDoubles:"Doubles",showPageRows:"All matches on this page"});
const state={findOpen:false,profileAll:'',findQuery:'',phaseFilter:'all',lang:(()=>{try{return localStorage.getItem('tt_lang')==='en'?'en':'el'}catch{return 'el'}})(),theme:(()=>{try{const kept=localStorage.getItem('tt_theme');return kept==='light'||kept==='dark'?kept:''}catch{return ''}})(), query:'', season:'all',type:'all',rankCategory:'all',rankDate:'latest',page:0,h2hQuery1:'',h2hQuery2:'',detailTab:'matches',withResults:true,eventTab:'',eventPlayer:'',eventCategory:'all',profileKind:'all',clubSeason:'',rosterCat:'',rosterSort:'',rosterDate:'',rosterShown:0,rosterKey:'',chartRange:'all',chartCat:''};
const t=k=>(dictionary[state.lang][k]||k);
const esc=v=>String(v===undefined||v===null?'':v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const lower=v=>String(v||'').toLocaleLowerCase('el-GR');
const romanize=v=>fold(v).replace(/ς/g,'σ').replace(/ου/g,'ou').replace(/αι/g,'ai').replace(/ει/g,'ei').replace(/οι/g,'oi').replace(/γγ/g,'ng').replace(/μπ/g,'b').replace(/ντ/g,'d').replace(/τσ/g,'ts').replace(/τζ/g,'tz').replace(/[αβγδεζηθικλμνξοπρστυφχψω]/g,c=>({'α':'a','β':'v','γ':'g','δ':'d','ε':'e','ζ':'z','η':'i','θ':'th','ι':'i','κ':'k','λ':'l','μ':'m','ν':'n','ξ':'x','ο':'o','π':'p','ρ':'r','σ':'s','τ':'t','υ':'y','φ':'f','χ':'ch','ψ':'ps','ω':'o'}[c]||c));
const fold=v=>String(v||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLocaleLowerCase('el-GR').replace(/ς/g,'σ');
// A row is found when it holds what was typed as it stands, or when every word typed starts a
// word of the row, in any order: in its name, its other spellings, its venue, season, category
// or kind, as written or in Latin letters. So "ΛΟΥΚΑΣ ΠΑΠΑΔΟΠΟΥΛΟΣ", "papad louk" and
// "ΠΑΠΑΔΟΠΟΥΛΟΣ ΛΟΥΚΑΣ" find the same athlete, and a surname with the first letter of a first
// name still narrows to it. A row's folded text and words are kept: every keystroke asks again.
const SEARCH_GAPS=/[^\p{L}\p{N}]+/u,searchKept=new WeakMap();
const searchParts=obj=>{let kept=searchKept.get(obj);if(!kept){const text=[obj.name,obj.region,obj.season,obj.aliases,obj.category,obj.type].filter(Boolean).map(v=>fold(v)+'\n'+romanize(v)).join('\n');kept={text,words:[...new Set(text.split(SEARCH_GAPS).filter(Boolean))]};searchKept.set(obj,kept);}return kept;};
const searchHit=(obj,q)=>{const typed=fold(q).trim().replace(/\s+/g,' ');if(!typed)return true;const {text,words}=searchParts(obj),asked=typed.split(SEARCH_GAPS).filter(Boolean);return text.includes(typed)||(asked.length>1&&asked.every(w=>words.some(x=>x.startsWith(w))));};
const datefmt=v=>{if(!v)return '—';const d=new Date(v+'T12:00:00Z');return Number.isNaN(d.getTime())?esc(v):new Intl.DateTimeFormat(state.lang==='el'?'el-GR':'en-GB',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}).format(d)};
// A stretch of days with what its two ends share said once: 3–4 Mar 2018, 31 Mar – 2 Apr 2018.
function rangefmt(from,to){
 if(from===to||from.slice(0,4)!==to.slice(0,4))return from===to?datefmt(from):`${datefmt(from)} – ${datefmt(to)}`;
 const same=from.slice(0,7)===to.slice(0,7),d=new Date(from+'T12:00:00Z');
 if(Number.isNaN(d.getTime()))return `${datefmt(from)} – ${datefmt(to)}`;
 return new Intl.DateTimeFormat(state.lang==='el'?'el-GR':'en-GB',same?{day:'numeric',timeZone:'UTC'}:{day:'numeric',month:'short',timeZone:'UTC'}).format(d)+(same?'–':' – ')+datefmt(to);
}
// Competitions of which the source says when they were held but not on which day each result was played
// (basis competition_dates in data/reviewed-dates.json). Their rows carry the last day, and every page
// shows the competition's dates in its place. No other result falls within those dates, so a day that
// has been added up without its competition is recognised by its date alone.
let playRangesOf=null;
function playRanges(){
 const spec=db.meta?.provenance?.coverage?.reviewed_dates;
 if(!playRangesOf||playRangesOf.spec!==spec){
  const event=new Map(),day=new Map();
  for(const [id,e] of Object.entries(spec?.events||{}))if(e.basis==='competition_dates'){event.set('ttscore-'+id,e.dates);day.set(e.dates[1],e.dates);}
  playRangesOf={spec,event,day};
 }
 return playRangesOf;
}
const playday=(date,event)=>{const known=playRanges(),dates=event?known.event.get(event):known.day.get(date);return dates&&dates[1]===date?rangefmt(...dates):datefmt(date);};
const playspan=(from,to)=>from===to?playday(from):`${datefmt(playRanges().day.get(from)?.[0]||from)} – ${datefmt(to)}`;
const eventById=new Map(db.events.map(v=>[v.id,v]));
const playerById=new Map(db.players.map(v=>[v.id,v]));
const clubById=new Map(db.clubs.map(v=>[v.id,v]));
// Winners of individual knockout draws, worked out by the build where the results leave no other
// reading (draw_winners in scripts/build.py): [competition, category, athlete, club of the match
// sheets]. A row that does not fit, or names a competition or an athlete the page does not hold,
// is passed over; a club it does not hold is left blank.
const winnersByEvent=new Map(),titlesByPlayer=new Map(),titlesByClub=new Map();
for(const r of Array.isArray(db.meta.winners)?db.meta.winners:[]){
 if(!Array.isArray(r)||r.length<4||![r[0],r[1],r[2]].every(v=>typeof v==='string'&&v)||!eventById.has(r[0])||!playerById.has(r[2]))continue;
 const row={event:r[0],category:r[1],player:r[2],club:typeof r[3]==='string'&&clubById.has(r[3])?r[3]:''};
 for(const [held,key] of [[winnersByEvent,row.event],[titlesByPlayer,row.player],[titlesByClub,row.club]])if(key){if(!held.has(key))held.set(key,[]);held.get(key).push(row);}
}
// Reviewed identity corrections from the build: {merged-away id: kept id} per kind.
// Old links to a merged identity open the kept one; its page names what it includes.
const corrected=db.meta.identity_corrections||{};
const keptId=(kind,id)=>(corrected[kind]&&Object.prototype.hasOwnProperty.call(corrected[kind],id))?corrected[kind][id]:id;
const mergedInto=(kind,id)=>Object.keys(corrected[kind]||{}).filter(k=>corrected[kind][k]===id).sort();
const REPORT_URL='https://github.com/thanospolimeridis/greek-tt-stats/issues/new';
const SITE_TITLE='Greek TT Archive';
let records=[];
const matchesByEvent=new Map(),matchesByPlayer=new Map(),completedByEvent=new Map();
function indexResults(){
 records=db.matches.filter(m=>m.status==='completed');
 matchesByEvent.clear();matchesByPlayer.clear();completedByEvent.clear();
 for(const [id,count] of Object.entries(db.meta.event_match_counts||{}))completedByEvent.set(id,count);
 for(const m of db.matches){
 if(!matchesByEvent.has(m.event_id))matchesByEvent.set(m.event_id,[]);
 matchesByEvent.get(m.event_id).push(m);
 for(const id of [m.player1_id,m.player2_id]){if(!matchesByPlayer.has(id))matchesByPlayer.set(id,[]);matchesByPlayer.get(id).push(m);}
 if(m.status==='completed'&&!db.meta.event_match_counts)completedByEvent.set(m.event_id,(completedByEvent.get(m.event_id)||0)+1);
 }
}
indexResults();
const totalSingles=()=>db.meta.verified_results??records.length;
const totalDoubles=()=>db.meta.table_counts?.doubles??(db.doubles||[]).length;

// The hosted site loads one public static result file per detail view. The
// portable page has no partitions and follows the original synchronous path.
const resultCache=new Map();
let activePart=null,pendingPart=null,loadVersion=0,loadError=false,updateAvailable=false,newerVersion='';
// The release this page was built from (VERSION, changed only by scripts/release.py),
// linked from the footer to the list of what each release changed.
const CHANGELOG_URL='https://github.com/thanospolimeridis/greek-tt-stats/blob/main/CHANGELOG.md';
const versionTag=()=>db.meta.version?` · ${external(CHANGELOG_URL,'v'+db.meta.version)}`:'';
function updateNotice(){
 if(!updateAvailable)return '';
 const el=state.lang==='el';
 const text=newerVersion?(el?`Η έκδοση ${newerVersion} του αρχείου είναι διαθέσιμη.`:`Version ${newerVersion} of the archive is available.`):(el?'Υπάρχουν νεότερα δεδομένα στο αρχείο.':'An updated archive is available.');
 return `<div class="container"><div class="statusbox" role="status"><span>${esc(text)}</span><button class="ghost-btn small" id="archive-update">${el?'Φόρτωση νέας έκδοσης':'Load update'}</button></div></div>`;
}
async function checkForUpdate(){
 if(updateAvailable)return;
 try{
  const response=await fetch('version.json',{cache:'no-store'});
  if(!response.ok)return;
  const version=await response.json();
  if(typeof version.release_id==='string'&&version.release_id!==db.meta.release_id){
   updateAvailable=true;
   // Named only when the number changed too: a rebuilt copy of the same release has a new id.
   if(typeof version.version==='string'&&version.version!==db.meta.version)newerVersion=version.version;
   // Do not interrupt a search or an open filter while announcing new data.
   if(!document.activeElement?.matches('input,select,textarea'))render();
  }
 }catch{/* A failed update check must not interrupt the current archive. */}
}
function useResults(payload){
 for(const kind of ['matches','doubles','fixtures'])db[kind]=payload[kind];
 db.rankingRows=payload.rankings===undefined?null:unpackRankings(payload.rankings);
 db.standings=payload.standings||[];
 db.matchRanks=unpackMatchRanks(payload.match_ranks);
 db.clubPlayers=payload.club_players||{};
 db.records=payload.records||null;
 indexResults();
}
function prepareResults(route){
 const parts=db.meta.partitions;if(!parts)return false;
 const kind=route.view==='h2h'?'player':route.view==='rankings'||route.view==='players'?'ranking':route.view;
 // The Athletes page needs a file only for a past snapshot; the latest one is inline.
 const id=route.view==='h2h'?h2hIds(route).find(Boolean)||'':route.view==='rankings'?(state.rankDate==='latest'?'':state.rankDate):route.view==='players'?state.rosterDate:route.id;
 const part=parts[kind]?.[id]||'';
 if(pendingPart!==null&&pendingPart!==part){loadVersion++;pendingPart=null;}
 if(activePart===part)return false;
 if(!part){useResults({matches:[],doubles:[],fixtures:[]});activePart='';return false;}
 if(resultCache.has(part)){
  const payload=resultCache.get(part);resultCache.delete(part);resultCache.set(part,payload);
  useResults(payload);activePart=part;return false;
 }
 if(pendingPart!==part){
  pendingPart=part;loadError=false;const version=++loadVersion;
  fetch(part).then(response=>{if(!response.ok)throw new Error('Result request failed');return response.json();}).then(payload=>{
   if(!['matches','doubles','fixtures'].every(k=>Array.isArray(payload[k])))throw new Error('Invalid result file');
   if(version!==loadVersion)return;
   resultCache.set(part,payload);
   if(resultCache.size>8)resultCache.delete(resultCache.keys().next().value);
   useResults(payload);activePart=part;pendingPart=null;render();
  }).catch(()=>{if(version===loadVersion){loadError=true;render();}});
 }
 const el=state.lang==='el';
 const message=loadError?(el?'Δεν ήταν δυνατή η φόρτωση των αποτελεσμάτων. Ανανεώστε τη σελίδα για νέα προσπάθεια.':'Results could not be loaded. Reload the page to try again.'):(el?'Φόρτωση αποτελεσμάτων…':'Loading results…');
 app.innerHTML=header()+updateNotice()+`<main class="container main"><div class="white-panel" role="${loadError?'alert':'status'}"><p>${esc(message)}</p>${loadError?`<button class="ghost-btn" id="archive-reload">${el?'Ανανέωση σελίδας':'Reload page'}</button>`:''}</div></main>`+footer();
 return true;
}

const getPlayer=id=>playerById.get(id)||{name:id||'—',id};
const getClub=id=>clubById.get(id)||{name:id||'—',id};
const getEvent=id=>eventById.get(id)||{name:id||'—',id};
const eventName=e=>esc(e.name||'—');
const link=(href,label,css='text-link')=>`<a class="${css}" href="${esc(href)}">${esc(label)}</a>`;
const external=(url,label)=>url&&/^https:\/\/[^\s"<>]+$/.test(url)?`<a class="text-link" href="${esc(url)}" rel="noopener noreferrer" target="_blank">${esc(label)} ↗</a>`:'';
const seasons=[...new Set(db.events.map(e=>e.season).filter(Boolean))].sort().reverse();
function hashRoute(){let hash;try{hash=decodeURIComponent(location.hash.replace(/^#\/?/,''))}catch{return {view:'404',id:''}};const [view, ...parts]=(hash||'home').split('/');const id=parts.join('/');return{view: view||'home', id:view==='player'?keptId('players',id):view==='club'?keptId('clubs',id):id};}
// Head to head keeps both athletes in the address, so a comparison can be linked: #h2h/<first>/<second>.
// A dash stands for a side that is not chosen yet.
function h2hIds(route=hashRoute()){if(route.view!=='h2h')return ['',''];const [a='',b='']=route.id.split('/');return [a,b].map(id=>id&&id!=='-'&&playerById.has(keptId('players',id))?keptId('players',id):'');}
const h2hHref=(a,b)=>'#h2h'+(a||b?'/'+(a?encodeURIComponent(a):'-')+(b?'/'+encodeURIComponent(b):''):'');
function navActive(name){const r=hashRoute();return r.view===name||(name==='events'&&r.view==='event')||(name==='players'&&['player','clubs','club'].includes(r.view))||(name==='clubs'&&r.view==='club')||(name==='h2h'&&r.view==='curves')?'active':'';}
// Brand mark: a bat and ball, coloured from the stylesheet tokens.
const LOGO=`<svg viewBox="0 0 24 24" aria-hidden="true"><rect class="logo-handle" x="14.9" y="12.2" width="3.4" height="8.4" rx="1.6" transform="rotate(-45 16.6 16.4)"/><circle class="logo-blade" cx="10.4" cy="10.2" r="6.6"/><circle class="logo-ball" cx="19.4" cy="5.4" r="2.2"/></svg>`;
// Athletes and clubs share one menu item; their pages switch between the two.
// Light or dark. The visitor's system setting decides (the stylesheet follows it by itself) unless
// they choose one with the button beside the language switch; the choice is then written on the
// root element as data-theme and kept in this browser as tt_theme, and nowhere else. Automatic
// removes both. The page's head sets the attribute before the first paint (src/template.html),
// because this script runs only after the inline data has been read.
const THEME_KEY='tt_theme';
const THEME_ICONS={
 auto:'<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8.25" fill="none" stroke="currentColor" stroke-width="2"/><path d="M12 3.75a8.25 8.25 0 0 1 0 16.5z" fill="currentColor"/></svg>',
 light:'<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2.5v2.2M12 19.3v2.2M2.5 12h2.2M19.3 12h2.2M5.3 5.3l1.55 1.55M17.15 17.15l1.55 1.55M5.3 18.7l1.55-1.55M17.15 6.85l1.55-1.55"/></svg>',
 dark:'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20.3 14.6A8.6 8.6 0 0 1 9.4 3.7a8.6 8.6 0 1 0 10.9 10.9z" fill="currentColor"/></svg>'};
function systemDark(){try{return typeof matchMedia==='function'&&!!matchMedia('(prefers-color-scheme: dark)').matches}catch{return false}}
function applyTheme(){const root=document.documentElement;if(!root||typeof root.setAttribute!=='function')return;if(state.theme)root.setAttribute('data-theme',state.theme);else root.removeAttribute('data-theme');}
// The button steps through the three settings, and its first press always changes what is shown:
// from automatic to the opposite of the system's setting, then to the other one, then back to automatic.
function nextTheme(){const system=systemDark()?'dark':'light',other=system==='dark'?'light':'dark';return !state.theme?other:state.theme===other?system:'';}
function themeButton(){const mode=state.theme||'auto',label=`${t('themeChange')} (${t('themeNow')}: ${t('theme_'+mode)})`;return `<button id="theme-switch" class="lang theme" data-theme-mode="${mode}" aria-label="${esc(label)}" title="${esc(label)}">${THEME_ICONS[mode]}</button>`;}
function header(){const items=['home','events','players','rankings','h2h','records'];return `<header class="topbar"><div class="container top-inner"><a href="#home" class="brand" aria-label="Greek TT Archive"><span class="brandmark">${LOGO}</span><span><span class="brandtitle">GREEK TT <span>ARCHIVE</span></span><span class="brandunder">ΕΠΙΤΡΑΠΕΖΙΑ ΑΝΤΙΣΦΑΙΡΙΣΗ</span></span></a><div class="top-right"><nav class="nav" id="main-nav" aria-label="Main navigation">${items.map((k,i)=>`<a href="#${k}" class="navlink ${navActive(k)} ${i===1?'navmobile':''}">${esc(t(k))}</a>`).join('')}</nav>${searchButton()}<button id="lang-switch" class="lang" aria-label="Switch language">${state.lang==='el'?'EN':'ΕΛ'}</button>${themeButton()}</div></div>${searchPanel()}</header>`;}
// Search from any page: a button in the header opens a panel under it with one box for athletes,
// competitions and clubs. The home page has its own box in view, so it gets no button.
const SEARCH_ICON='<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 21 21"/></svg>';
const searchOffered=()=>hashRoute().view!=='home';
function searchButton(){return searchOffered()?`<button id="search-open" class="lang theme find" aria-label="${esc(t('searchOpen'))}" title="${esc(t('searchOpen'))}" aria-expanded="${state.findOpen}" aria-controls="search-panel">${SEARCH_ICON}</button>`:'';}
function searchPanel(){
 if(!state.findOpen||!searchOffered())return '';
 return `<div class="topsearch" id="search-panel" role="search"><div class="container topsearch-inner"><label class="sr-only" for="search-all">${esc(t('searchOpen'))}</label><input class="control" type="search" id="search-all" autocomplete="off" placeholder="${esc(t('search'))}" value="${esc(state.findQuery)}"><button type="button" id="search-close" class="topsearch-close" aria-label="${esc(t('searchClose'))}" title="${esc(t('searchClose'))}"><span aria-hidden="true">✕</span></button><div id="search-all-results">${searchResults(state.findQuery,true)}</div></div></div>`;
}
// Where the cursor is in the header's search box, or null when it is not there. The page can be
// drawn again while someone types (a result file or a new release arriving): the box then keeps
// the cursor, so a phone's keyboard does not close mid-word.
function searchCaret(){const el=state.findOpen&&typeof document.activeElement==='object'?document.activeElement:null;return el&&el.id==='search-all'?(typeof el.selectionStart==='number'?el.selectionStart:String(el.value||'').length):null;}
// Opening puts the cursor in the box; closing gives it back to the button that opened it.
function searchToggle(open){
 state.findOpen=open;if(!open)state.findQuery='';render();
 const el=document.getElementById(open?'search-all':'search-open');if(el&&el.focus)el.focus();
}
// On a phone the menu is wider than the screen and scrolls sideways. The current page's item is
// brought into view, and a fade marks each side that holds more items (see .nav.more-* in the CSS).
function navEdges(nav){const max=nav.scrollWidth-nav.clientWidth;nav.classList.toggle('more-left',max>1&&nav.scrollLeft>1);nav.classList.toggle('more-right',max>1&&nav.scrollLeft<max-1);}
function navFit(){const nav=document.getElementById('main-nav');if(!nav||typeof nav.scrollWidth!=='number'||!nav.classList)return;const active=nav.querySelector&&nav.querySelector('.navlink.active');if(active&&nav.scrollWidth>nav.clientWidth){const left=active.offsetLeft-nav.offsetLeft,want=left-(nav.clientWidth-active.offsetWidth)/2;nav.scrollLeft=Math.max(0,Math.min(want,nav.scrollWidth-nav.clientWidth));}navEdges(nav);}
function footer(){return `<footer class="footer"><div class="container footer-inner"><div><strong>Greek TT Archive</strong><p>${esc(t('siteFooter'))}</p></div><div><div class="footer-code">${esc(t('openData'))}${versionTag()}<span id="visit-total">${visitsTag()}</span></div><p>${external('https://app.ttscore.io/customer/24','TTScore')} · ${link('#about',t('dataTransparency'))} · ${external(REPORT_URL,t('reportIssue'))}${feedbackOn()?' · '+link('#feedback',t('feedback')):''}</p></div></div></footer>`;}
// Home search: a few athletes, competitions and clubs for the typed text, each a link.
// A number alone is also tried as a federation registration number.
function homeSearch(){return searchResults(state.query);}
// What a search for anything finds: athletes, competitions and clubs, a few of each. The home
// page's box and the header's panel show the same.
function searchResults(typed,live=false){
 const q=String(typed||'').trim();if(!q)return '';
 const hits=(list,n)=>list.filter(v=>searchHit(v,q)).slice(0,n);
 const byReg=/^\d+$/.test(q)?playerById.get('httf-'+q):null;
 const players=[...(byReg?[byReg]:[]),...hits(db.players,6).filter(p=>p!==byReg)].slice(0,6);
 const hit=(href,name,meta)=>`<a class="search-hit" href="${esc(href)}"><span class="listname">${esc(name)}</span><span class="listmeta">${esc(meta)}</span></a>`;
 const group=(key,rows)=>rows.length?`<div class="search-group">${esc(t(key))}</div>${rows.join('')}`:'';
 const body=group('players',players.map(p=>hit('#player/'+encodeURIComponent(p.id),p.name,clubLine(listedClub(p).id,p.id))))
  +group('events',hits(db.events,5).map(e=>hit('#event/'+encodeURIComponent(e.id),e.name,[t('kind_'+eventKind(e)),e.season].filter(Boolean).join(' · '))))
  +group('clubs',hits(db.clubs,4).map(c=>hit('#club/'+encodeURIComponent(c.id),c.name,c.region||'')));
 return `<div class="searchresults" role="region"${live?' aria-live="polite"':''} aria-label="${esc(t('results'))}">${body||`<p class="search-none">${esc(t('tableEmpty'))}</p>`}</div>`;
}
function hero(){
 const quick=[['events','events'],['players','players'],['clubs','clubs'],['rankings','rankings'],['records','records'],['about','howItWorks']];
 return `<section class="hero"><div class="container heroinner"><div class="herocopy"><div class="eyebrow"><span class="tiny-dot"></span>${esc(t('archive'))}</div><h1>${esc(t('heroTitle'))} <strong>${esc(t('heroHighlight'))}</strong></h1><p>${esc(t('heroCopy'))}</p></div><div class="hero-search" role="search"><label class="sr-only" for="search-home">${esc(t('search'))}</label><input class="control" type="search" id="search-home" autocomplete="off" placeholder="${esc(t('search'))}" value="${esc(state.query)}">${homeSearch()}</div><div class="heroact">${quick.map(([href,key])=>`<a class="light-btn" href="#${href}">${esc(t(key))}</a>`).join('')}</div>${statsBand()}${freshness()}</div></section>`;
}
// How fresh the archive is: the newest result, the last check of the source and the ranking in force.
function freshness(){const d=db.meta.data_through||{};const parts=[['results','freshResults'],['checked','freshChecked'],['rankings','freshRankings']].filter(([k])=>d[k]).map(([k,label])=>`${esc(t(label))} ${datefmt(d[k])}`);return parts.length?`<p class="fresh-note">${parts.join(' · ')}</p>`:'';}
function statsBand(){const values=[[db.events.length,'sourceEvents'],[db.players.length,'playersIndexed'],[totalSingles(),'matchesVerified'],[seasons.length,'seasons']];return `<section class="stats-band" aria-label="Archive coverage">${values.map(([v,k])=>`<div class="stat"><div class="statnum">${v.toLocaleString(state.lang==='el'?'el-GR':'en-US')}</div><div class="statlabel">${esc(t(k))}</div></div>`).join('')}</section>`;}
// Shown only when there is nothing to list. The reminder that statistics cover imported matches
// alone stays in the page notes and on About, not in a box on every page.
function statusBox(message){const key=message||(totalSingles()?'statsNotComplete':'dataPending');if(key==='statsNotComplete')return '';return `<div class="statusbox" role="status"><span class="circle">ⓘ</span><div><strong>${esc(t('coverage'))}:</strong> ${esc(t(key))}</div></div>`;}
function paginate(rows){const size=50;const pages=Math.max(1,Math.ceil(rows.length/size));state.page=Math.max(0,Math.min(state.page,pages-1));return {rows:rows.slice(state.page*size,(state.page+1)*size),controls:pages>1?`<div class="filters"><button class="ghost-btn small" id="page-prev" ${state.page===0?'disabled':''}>${esc(t('previous'))}</button><span>${state.page+1} / ${pages} · ${rows.length}</span><button class="ghost-btn small" id="page-next" ${state.page===pages-1?'disabled':''}>${esc(t('next'))}</button></div>`:''};}
// The Competitions list shows one season at a time and opens on the current one, the newest in the catalogue.
const eventSeason=()=>seasons.includes(state.season)?state.season:seasons[0]||'all';
// Competitions the last source check found not yet started, and still without results. They are
// listed apart, above the season's list, so the results-only box and the type counts keep meaning
// what they say. The check's date decides where a competition is listed, not the visitor's clock:
// it stays here, said as of that check, until a later check brings its results. Only its label
// reads the clock (plannedKey), so that a competition is not called scheduled after its day.
let plannedCache=null;
function plannedIds(){if(!plannedCache){const b=db.meta.provenance?.coverage?.batch||{};plannedCache=new Set((b.deferred||[]).filter(d=>d.reason==='not_started_by_cutoff').map(d=>'ttscore-'+d.event));}return plannedCache;}
const isPlanned=e=>plannedIds().has(e.id)&&!(completedByEvent.get(e.id)||0);
// Today's date in Greece as YYYY-MM-DD, from the visitor's clock. It is read in the browser each
// time a page is drawn and never written into the build.
function todayIso(){
 const iso=d=>[d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-');
 try{const p=Object.fromEntries(new Intl.DateTimeFormat('en-GB',{timeZone:'Europe/Athens',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date()).map(x=>[x.type,x.value]));return /^\d{4}$/.test(p.year)?`${p.year}-${p.month}-${p.day}`:iso(new Date());}catch{return iso(new Date());}
}
// What a scheduled competition's own dates say today: before its first day it is scheduled, from
// its first day to its last it is scheduled for today, and after that its results are awaited.
// This says what the source's dates say, not that play took place: the source may have moved it.
function plannedKey(e){
 const first=String(e.start_date||e.end_date||''),last=String(e.end_date||e.start_date||''),today=todayIso();
 return !first||today<first?'planned':today<=last?'plannedToday':'plannedPast';
}
const plannedTag=e=>`<span class="tag is-planned">${esc(t(plannedKey(e)))}</span>`;
// Soonest first, in one season or in all.
function plannedEvents(season='all'){
 const day=e=>String(e.start_date||e.end_date||'');
 return db.events.filter(e=>(season==='all'||e.season===season)&&isPlanned(e))
  .sort((a,b)=>day(a).localeCompare(day(b))||String(a.end_date||'').localeCompare(String(b.end_date||''))||String(a.name||'').localeCompare(String(b.name||''),'el')||a.id.localeCompare(b.id));
}
function plannedNote(){const asOf=db.meta.provenance?.coverage?.batch?.as_of;return `<p class="source-note">${asOf?`${esc(t('plannedAsOf'))} ${datefmt(asOf)}. `:''}${esc(t('plannedLater'))}</p>`;}
function plannedSection(){
 if(state.type!=='all')return '';
 const rows=plannedEvents(eventSeason()).filter(e=>searchHit(e,state.query));
 if(!rows.length)return '';
 return `<div class="list-head"><span class="list-title">${esc(t('plannedList'))}</span><span class="smallmuted">${rows.length}</span></div><div class="event-list">${rows.map(eventRow).join('')}</div>${plannedNote()}`;
}
// Home panel: the four soonest scheduled competitions, above the latest ones; all of them are on Competitions.
function homePlanned(){
 const rows=plannedEvents();if(!rows.length)return '';
 return `<div class="home-planned"><div class="section-header"><h3>${esc(t('plannedHome'))}</h3><a class="text-link" href="#events">${esc(t('plannedAll'))} · ${rows.length} →</a></div><div class="event-list">${rows.slice(0,4).map(eventRow).join('')}</div>${plannedNote()}</div>`;
}
function filteredEvents(kind=state.type){const season=eventSeason();return db.events.filter(e=>(season==='all'||e.season===season)&&(kind==='all'||eventKind(e)===kind)&&!isPlanned(e)&&(!state.withResults||(completedByEvent.get(e.id)||0)>0)&&searchHit(e,state.query));}
function eventFilters(){const kinds=['all',...EVENT_KINDS];return `<div class="searchpanel"><div class="filters" style="margin:0"><label class="sr-only" for="search-events">${esc(t('search'))}</label><input class="control" type="search" id="search-events" placeholder="${esc(t('search'))}" value="${esc(state.query)}"><label class="sr-only" for="season-filter">${esc(t('season'))}</label><select class="control" id="season-filter">${seasons.map(s=>`<option value="${esc(s)}" ${s===eventSeason()?'selected':''}>${esc(s)}</option>`).join('')}</select><label class="checkline"><input type="checkbox" id="results-only" ${state.withResults?'checked':''}> ${esc(t('onlyResults'))}</label></div><div class="kind-chips" role="group" aria-label="${esc(t('type'))}">${kinds.map(k=>[k,filteredEvents(k).length]).filter(([k,n])=>n||k==='all'||state.type===k).map(([k,n])=>`<button type="button" class="chip ${state.type===k?'active':''}" data-kind="${k}" aria-pressed="${state.type===k}">${k==='all'?esc(t('filterAll')):`<i class="dot kind-${k}"></i>${esc(t('kind_'+k))}`} · ${n}</button>`).join('')}</div></div>`;}
function eventsSection(){const rows=filteredEvents(),page=paginate(rows),from=state.page*50;return plannedSection()+`<div class="list-head"><span class="list-title">${esc(t('eventList'))}</span><span class="smallmuted">${rows.length?`${from+1}–${from+page.rows.length} / ${rows.length}`:''}</span></div>`+(page.rows.length?`<div class="event-list">${page.rows.map(eventRow).join('')}</div>${page.controls}`:empty('noEvents'));}
function empty(k,icon='◌'){return `<div class="empty"><div class="empty-icon" aria-hidden="true">${icon}</div><h3>${esc(t('dataPendingShort'))}</h3><p>${esc(t(k))}</p><a class="ghost-btn small" href="#about">${esc(t('howItWorks'))} →</a></div>`;}
// The three athletes of a list's top 100 who gained the most places since the category's previous list.
function rankClimbers(cat,date){
 const rows=db.rankings.filter(r=>r.category===cat&&r.date===date&&r.rank<=100&&r.previous_rank>r.rank)
  .sort((a,b)=>(b.previous_rank-b.rank)-(a.previous_rank-a.rank)||a.rank-b.rank||String(a.player_id).localeCompare(String(b.player_id))).slice(0,3);
 return rows.length?`<div class="rank-climb"><div class="smallmuted">${esc(t('rankClimbers'))}</div>${rows.map(r=>`<a class="rank-climb-row" href="#player/${encodeURIComponent(r.player_id)}"><span class="listname ellipsis">${esc(getPlayer(r.player_id).name)}</span>${rankMove(r)}<span class="rank-num">#${esc(r.rank)}</span></a>`).join('')}</div>`:'';
}
// Home panel: the first five of the two senior lists in the latest official ranking, and each list's climbers.
function homeRankings(){
 const idx=rankingIndex(),cats=idx.cats.slice(0,2);if(!cats.length)return '';
 const groups=cats.map(cat=>{const date=idx.latestDate.get(cat);
  const rows=db.rankings.filter(r=>r.category===cat&&r.date===date).sort((a,b)=>a.rank-b.rank).slice(0,5);
  return `<div class="rank-group"><div class="rank-group-head"><strong>${esc(cat)}</strong><span class="smalltext">${datefmt(date)}</span></div>${rows.map(r=>`<a class="rank-row" href="#player/${encodeURIComponent(r.player_id)}"><span class="rank-num">${esc(r.rank)}</span><span class="listname ellipsis">${esc(getPlayer(r.player_id).name)}</span><span class="rank-points">${r.points==null?'—':esc(fmtPoints(r.points))}</span></a>`).join('')}${rankClimbers(cat,date)}</div>`;}).join('');
 return `<section class="white-panel home-ranks"><div class="section-header"><h3>${esc(t('topRanked'))}</h3><a class="text-link" href="#rankings">${esc(t('rankings'))} →</a></div>${groups}</section>`;
}
// Home: highlights of the latest week of play. The build picks the week and the rows
// (weekly_digest in build.py), because the hosted page holds no matches.
// Followed athletes and clubs: a list the visitor makes with the star on a profile. It is kept in
// this browser's localStorage and nowhere else, and no request is ever made because of it: the
// home strip reads the build's own summary (meta.latest, see latest_days in build.py), since asking
// the host for a followed athlete's file would tell it who is followed.
// The list is read again for every use and every change, never cached, so stars set in two open
// tabs add up instead of the last tab overwriting the other.
const FOLLOW_KEY='tt_follow',FOLLOW_KINDS={player:'players',club:'clubs'},FOLLOW_MAX=200,FOLLOW_ROWS=6;
let followFallback=null; // the list for this visit, once the browser has refused to keep it
// Whatever the browser holds is taken as untrusted: anything not in the expected shape is no list.
function parseFollows(raw){
 const list={players:[],clubs:[]};let data=null;
 try{data=JSON.parse(raw)}catch{return list}
 if(!data||typeof data!=='object'||Array.isArray(data))return list;
 for(const key of Object.keys(list)){
  if(!Array.isArray(data[key]))continue;
  for(const id of data[key])if(typeof id==='string'&&id&&id.length<=200&&!list[key].includes(id)&&list[key].length<FOLLOW_MAX)list[key].push(id);
 }
 return list;
}
function readFollows(){
 if(followFallback)return followFallback;
 try{return parseFollows(localStorage.getItem(FOLLOW_KEY))}catch{return followFallback={players:[],clubs:[]}}
}
function writeFollows(list){
 if(followFallback){followFallback=list;return;}
 try{localStorage.setItem(FOLLOW_KEY,JSON.stringify(list))}catch{followFallback=list}
}
const followKnown=key=>key==='players'?playerById:clubById;
// A stored id that was since merged away is read as the profile it became; one the archive does
// not know is passed over, and stays stored.
function followedIds(key){return [...new Set(readFollows()[key].map(id=>keptId(key,id)))].filter(id=>followKnown(key).has(id))}
function toggleFollow(kind,id){
 const key=FOLLOW_KINDS[kind];if(!key||!followKnown(key).has(id))return;
 const list=readFollows(),others=list[key].filter(v=>keptId(key,v)!==id);
 writeFollows({...list,[key]:others.length===list[key].length?[...others,id]:others});
}
// A star was pressed: change the list, redraw, and keep the keyboard where it was. On a profile the
// star is redrawn in its new state. On the home strip its row is gone: focus goes to the star that
// took its place, else to the one before it, else (the strip is gone) to the heading now first on the page.
function followPressed(star){
 const value=star.getAttribute('data-follow')||'',cut=value.indexOf(':'),same=el=>el.getAttribute('data-follow')===value;
 const stars=()=>typeof document.querySelectorAll==='function'?[...document.querySelectorAll('[data-follow]')]:[];
 const at=stars().findIndex(same);
 toggleFollow(value.slice(0,cut),value.slice(cut+1));render();
 const left=stars(),next=left.find(same)||(at<0?null:left[Math.min(at,left.length-1)]);
 if(next){next.focus();return;}
 const head=at<0||typeof document.querySelector!=='function'?null:document.querySelector('main h2,main h3')||document.querySelector('main');
 if(head){head.setAttribute('tabindex','-1');head.focus();}
}
function followButton(kind,id){
 const on=followedIds(FOLLOW_KINDS[kind]).includes(id);
 return `<button type="button" class="ghost-btn small follow-btn" data-follow="${esc(kind+':'+id)}" aria-pressed="${on}" title="${esc(t('followHint'))}"><span aria-hidden="true">${on?'★':'☆'}</span> ${esc(t(on?'following':'follow'))}</button>`;
}
// The followed of one kind with the build's latest day for each, newest day first.
function followRows(key){
 const latest=(db.meta.latest||{})[key]||{},name=id=>followKnown(key).get(id).name||'';
 return followedIds(key).map(id=>({id,day:Array.isArray(latest[id])&&ISO_DAY.test(latest[id][0])?latest[id]:null}))
  .sort((a,b)=>(b.day?b.day[0]:'').localeCompare(a.day?a.day[0]:'')||name(a.id).localeCompare(name(b.id),'el')||a.id.localeCompare(b.id));
}
function followRow(kind,id,name,meta,day){
 const stop=`<button type="button" class="follow-star" data-follow="${esc(kind+':'+id)}" aria-label="${esc(t('followStop'))} ${esc(name)}" title="${esc(t('followStop'))}">★</button>`;
 return digestRow(link('#'+kind+'/'+encodeURIComponent(id),name,'listname'),meta.filter(Boolean).join(' · '),`${day?`<b>${esc(day[1])}–${esc(day[2])}</b>`:''}${stop}`);
}
const followDay=(day,event)=>day?playday(day[0],event)+digestWhere({event}):esc(t('followNoResults'));
function followedPlayer({id,day}){
 const p=getPlayer(id),rank=(rankingIndex().byPlayer.get(id)||[])[0];
 const club=listedClub(p).id;
 return followRow('player',id,p.name,[clubById.has(club)?esc(getClub(club).name):'',rank?`<b>#${esc(rank.rank)}</b> ${esc(rank.category)} ${rankMove(rank)}`:'',followDay(day,day&&day[3])],day);
}
function followedClub({id,day}){
 return followRow('club',id,getClub(id).name,[followDay(day,day&&day[4]),day&&day[3]?`${esc(day[3])} ${esc(t('followDraws'))}`:''],day);
}
// The home page's strip of those followed; nothing at all when no one is.
function followingStrip(){
 const panels=[['players',followedPlayer,'followPlayersNote'],['clubs',followedClub,'followClubsNote']].map(([key,draw,note])=>{
  const rows=followRows(key);if(!rows.length)return '';
  const all=state.followAll||rows.length<=FOLLOW_ROWS;
  return `<section class="white-panel"><h3>${esc(t(key))} · ${rows.length}</h3>${(all?rows:rows.slice(0,FOLLOW_ROWS)).map(draw).join('')}${rows.length>FOLLOW_ROWS?`<button type="button" class="text-link follow-all" id="follow-all-${key}" aria-expanded="${all}">${esc(t(all?'followFewer':'followAll'))}${all?'':' · '+rows.length}</button>`:''}<p class="source-note">${esc(t(note))}</p></section>`;
 }).filter(Boolean);
 return panels.length?`<section class="digest following" aria-labelledby="following-title"><div class="section-header"><h3 id="following-title">${esc(t('following'))}</h3></div><div class="digest-grid">${panels.join('')}</div><p class="source-note">${esc(t('followKept'))}</p></section>`:'';
}
function digestRow(main,meta,value){return `<div class="digest-row"><div class="digest-main">${main}<div class="listmeta">${meta}</div></div><div class="digest-value">${value}</div></div>`;}
const digestPlayer=id=>link('#player/'+encodeURIComponent(id),getPlayer(id).name,'listname');
const digestScore=pair=>Array.isArray(pair)?esc(pair.join('–')):'';
// The competition as a quiet link. The day is left out: the block is headed by its week.
const digestWhere=r=>r.event?' · '+link('#event/'+encodeURIComponent(r.event),getEvent(r.event).name,'digest-event'):'';
function weekDigest(){
 const d=db.meta.digest;if(!d||!d.matches)return '';
 const num=v=>Number(v).toLocaleString(state.lang==='el'?'el-GR':'en-US');
 const counts=[[d.matches,d.matches===1?'digestMatch':'digestMatches'],[d.events,d.events===1?'digestEvent':'digestEvents'],[d.players,'digestPlayers']].filter(([v])=>v).map(([v,k])=>`<b>${num(v)}</b> ${esc(t(k))}`).join(' · ');
 const panel=(title,note,rows)=>rows?`<section class="white-panel"><h3>${esc(t(title))}</h3>${rows}<p class="source-note">${esc(t(note))}</p></section>`:'';
 // Best wins come list by list, as the build chose them. The beaten opponent is a position, not a name: the list is of wins, not of defeats.
 const lists=new Map();for(const r of d.best_wins||[]){const cat=r.category||'';if(!lists.has(cat))lists.set(cat,[]);lists.get(cat).push(r);}
 const best=sortCategories(lists.keys()).map(cat=>`<div class="rank-group"><div class="rank-group-head"><strong>${esc(cat)}</strong></div>${lists.get(cat).map(r=>digestRow(digestPlayer(r.player),`<b>#${esc(r.position)}</b> ${esc(t('digestBeat'))} <b>#${esc(r.beaten)}</b>${digestWhere(r)}`,`<b>${digestScore(r.score)}</b>`)).join('')}</div>`).join('');
 const close=(d.closest||[]).map(r=>{const games=r.games||[];return digestRow(`${digestPlayer(r.winner)} <span class="smallmuted">–</span> ${digestPlayer(r.loser)}`,`${esc(games.map(g=>g.join('–')).join(', '))}${digestWhere(r)}`,`<b>${digestScore(games[games.length-1])}</b>`)}).join('');
 const most=(d.most_wins||[]).map(r=>digestRow(digestPlayer(r.player),`${esc(t('digestGames'))} ${digestScore(r.games)}`,`<b>${esc(r.won)}–${esc(r.lost)}</b>`)).join('');
 return `<section class="digest" aria-labelledby="digest-title"><div class="section-header"><h3 id="digest-title">${esc(t('digestTitle'))}</h3><span class="smalltext">${datefmt(d.from)} – ${datefmt(d.to)}</span></div><p class="digest-counts">${counts}</p><div class="digest-grid">${panel('digestBest','digestBestNote',best)}${panel('digestClose','digestCloseNote',close)}${panel('digestMost','digestMostNote',most)}</div><p class="source-note">${esc(t('digestNote'))}</p></section>`;
}
// The home list leads with competitions that already have results, newest first.
function landing(){const played=db.events.filter(e=>(completedByEvent.get(e.id)||0)>0),latest=(played.length?played:db.events).slice(0,8),ranks=homeRankings();return hero()+`<main class="container main">${statusBox()}${followingStrip()}${weekDigest()}<div class="home-grid ${ranks?'':'single'}"><section>${homePlanned()}<div class="section-header"><h3>${esc(t('latestRecords'))}</h3><a class="text-link" href="#events">${esc(t('allEvents'))} →</a></div>${latest.length?`<div class="event-list">${latest.map(eventRow).join('')}</div>`:empty('noEvents')}<p class="source-note">${esc(t('latestDesc'))}</p></section>${ranks}</div></main>`;}
function crumb(parts){return `<div class="breadcrumbs">${parts.map((p,i)=>i===parts.length-1?`<span>${esc(p[1])}</span>`:`<a href="#${esc(p[0])}">${esc(p[1])}</a><span>›</span>`).join('')}</div>`;}
function eventsPage(){return `<main class="container main">${crumb([['home',t('home')],['events',t('events')]])}<h1 class="sr-only">${esc(t('events'))}</h1>${eventFilters()}${statusBox()}${eventsSection()}</main>`;}
function completedForPlayer(id){return (matchesByPlayer.get(id)||[]).filter(m=>m.status==='completed')}
function playerStats(id){const ms=completedForPlayer(id);const wins=ms.filter(m=>m.winner_id===id).length;return{ms,wins,losses:ms.length-wins,rate:ms.length?Math.round(wins/ms.length*100):null}}
function dataTable(headers,rows,emptyKey='tableEmpty'){return rows.length?`<div class="table-wrap"><table><thead><tr>${headers.map(h=>`<th scope="col">${esc(t(h))}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`:empty(emptyKey)}
function singlesSource(m){
 const note=state.lang==='el'?'Ελεγμένο απλό · Ελλιπές φύλλο ομάδων':'Verified singles · Incomplete team sheet';
 return (m.reviewed_fixture?`<div class="smalltext">${esc(note)} #${esc(m.reviewed_fixture)}</div>`:'')+external(m.source_url,t('source'));
}
function matchRow(m,id){
 const reverse=id===m.player2_id;
 const counterpart=id?(reverse?m.player1_id:m.player2_id):null;
 const scores=reverse?[m.score2,m.score1]:[m.score1,m.score2];
 const score=scores.every(v=>v!==null&&v!==undefined&&v!=='')?scores.join('–'):'—';
 const games=(m.games||[]).map(g=>(reverse?[g[1],g[0]]:g).join('–')).join(', ');
 const result=id&&m.status==='completed'?(m.winner_id===id?'✓':'✕'):'';
 return `<tr><td>${playday(m.date,m.event_id)}</td><td>${id?link('#player/'+encodeURIComponent(counterpart),getPlayer(counterpart).name):link('#player/'+encodeURIComponent(m.player1_id),getPlayer(m.player1_id).name)+' <span class="smalltext">vs</span> '+link('#player/'+encodeURIComponent(m.player2_id),getPlayer(m.player2_id).name)}</td><td><span class="score ${result?(result==='✓'?'win':'loss'):''}">${esc(result)} ${esc(score)}</span>${games?`<details><summary>${esc(t('games'))}</summary>${esc(games)}</details>`:''}<div class="smalltext">${esc(t(m.status))}</div></td><td>${link('#event/'+encodeURIComponent(m.event_id),getEvent(m.event_id).name)}<div class="smalltext">${esc(t(m.phase||'league'))} · ${esc(m.category||'')}</div></td><td>${singlesSource(m)}</td></tr>`;
}
function fixturesTable(fixtures){return dataTable(['date','club','score','opponent','source'],fixtures.map(f=>`<tr><td>${playday(f.date,f.event_id)}</td><td>${link('#club/'+encodeURIComponent(f.home_club_id),getClub(f.home_club_id).name)}</td><td><span class="score">${f.home_score??'—'}–${f.away_score??'—'}</span><div class="smalltext">${esc(t(f.status))}</div></td><td>${link('#club/'+encodeURIComponent(f.away_club_id),getClub(f.away_club_id).name)}</td><td>${external(f.source_url,t('source'))}</td></tr>`),'noFixtures');}
function doublesTable(rows,keep=Infinity){return dataTable(['date','players','score','events','source'],clipRows(rows.map(m=>`<tr><td>${playday(m.date,m.event_id)}</td><td>${esc(m.side1_name)}<br>vs<br>${esc(m.side2_name)}<div class="smalltext">${esc(t(m.identity_status==='resolved_members'?'resolvedPairs':'sourcePairs'))}</div></td><td><span class="score">${m.score1}–${m.score2}</span><details><summary>${esc(t('games'))}</summary>${(m.games||[]).map(g=>g.join('–')).join(', ')}</details></td><td>${link('#event/'+encodeURIComponent(m.event_id),getEvent(m.event_id).name)}<div>${esc(t(m.phase||'doubles'))}${m.category?' · '+esc(m.category):''}</div></td><td>${external(m.source_url,t('source'))}</td></tr>`),keep),'noDoubles');}
// Doubles partners on a profile: who the athlete played doubles with, and each pair's record
// together. Only a match whose four members are all identified tells who played with whom, so a
// match the source gives as pair labels alone is not counted, and neither is a row that does not
// fit (not completed, a member missing or named twice, no winning side, a partner the page does
// not know). The panel follows the profile's competition filter, like the panels beside it.
// Pairs are ordered by matches together and then by name, never by the result.
function doublesPartners(id){
 const pairs=new Map(),named=v=>typeof v==='string'&&v!=='';
 for(const m of db.doubles||[]){
  const sides=[[m.player1_id,m.partner1_id],[m.player2_id,m.partner2_id]],members=sides.flat();
  const mine=sides.findIndex(side=>side.includes(id)),winner=['1','2'].indexOf(String(m.winner_side));
  if(m.status!=='completed'||mine<0||winner<0||!members.every(named)||new Set(members).size!==4)continue;
  const kind=eventKind(getEvent(m.event_id));
  if(state.profileKind!=='all'&&(TEAM_KINDS.includes(kind)?'team':kind)!==state.profileKind)continue;
  const partner=sides[mine].find(v=>v!==id);
  if(!playerById.has(partner))continue;
  const pair=pairs.get(partner)||{id:partner,name:String(getPlayer(partner).name||''),played:0,won:0};
  pair.played++;if(winner===mine)pair.won++;pairs.set(partner,pair);
 }
 if(!pairs.size)return '';
 const rows=[...pairs.values()].sort((a,b)=>b.played-a.played||a.name.localeCompare(b.name,'el')||a.id.localeCompare(b.id));
 return `<section class="white-panel pairs-panel"><h3>${esc(t('pairsTitle'))}</h3>${rows.map(p=>`<div class="stat-row"><span>${link('#player/'+encodeURIComponent(p.id),p.name)}</span><span><span class="smallmuted">${p.played} ${esc(t(p.played===1?'pairMatch':'pairMatches'))}</span> · <b>${p.won}–${p.played-p.won}</b></span></div>`).join('')}<p class="source-note">${esc(t('pairsNote'))}</p></section>`;
}
Object.assign(dictionary.en,{
 historyTab:'Historical results', historyNote:'The league recorded these fixtures as walkovers after the team withdrew. The archive preserves the played scores and excludes them from its statistics.',
 playedSheet:'Played', historyExport:'Download historical results (JSON)', noSheet:'No played results', historySchedule:'Final schedule', historySheet:'Match sheet'
});
Object.assign(dictionary.el,{
 historyTab:'Ιστορικά αποτελέσματα', historyNote:'Μετά την αποχώρηση της ομάδας οι συναντήσεις κατακυρώθηκαν άνευ αγώνα. Το αρχείο διατηρεί τα σκορ που σημειώθηκαν στο τραπέζι και τα εξαιρεί από τα στατιστικά του.',
 playedSheet:'Στο τραπέζι', historyExport:'Λήψη ιστορικών αποτελεσμάτων (JSON)', noSheet:'Χωρίς καταγεγραμμένα παιχνίδια', historySchedule:'Τελικό πρόγραμμα', historySheet:'Φύλλο αγώνα'
});
function historyPanel(history,player){
 if(!history)return '';
 const fixtures=player?history.fixtures.map(f=>({...f,results:f.results.filter(r=>r.sides.some(side=>side.includes(player)))})).filter(f=>f.results.length):history.fixtures;
 if(!fixtures.length)return '';
 const side=ids=>ids.map(id=>link('#player/'+encodeURIComponent(id),getPlayer(id).name)).join(' / ');
 const rows=fixtures.map(f=>{
  const label=f.clubs.map(id=>link('#club/'+encodeURIComponent(id),getClub(id).name)).join(' – ');
  const actual=f.played?esc(t('playedSheet'))+' '+f.played.join('–'):esc(t('noSheet'));
  const games=f.results.map(r=>`<li data-history-id="${esc(r.id)}">${side(r.sides[0])} <strong>${r.score.join('–')}</strong> ${side(r.sides[1])} <span class="smallmuted">(${r.games.map(g=>g.join('–')).join(', ')})</span></li>`).join('');
  return `<article class="white-panel"><h4>${datefmt(f.date)} · ${label}</h4><p>${actual} · W.O. ${f.official.join('–')} ${external(f.url,t('historySheet'))}</p>${games?`<ol>${games}</ol>`:''}</article>`;
 }).join('');
 const action=player?link('#event/'+history.event_id,getEvent(history.event_id).name):`<a class="text-link" download="a2-history.json" href="data:application/json;charset=utf-8,${encodeURIComponent(JSON.stringify(history))}">${esc(t('historyExport'))}</a>`;
 const body=`<p>${esc(t('historyNote'))}</p><p>${external(history.schedule,t('historySchedule'))} · ${action}</p>${rows}`;
 return player?`<details class="white-panel"><summary>${esc(t('historyTab'))} · ${fixtures.reduce((n,f)=>n+f.results.length,0)}</summary>${body}</details>`:body;
}

Object.assign(dictionary.en,{
 groupNote:'The schedule records scores, but the final group table marks these matches W.O. and omits them from the totals. The archive excludes them from its statistics.',
 groupTable:'Group table', walkoverTab:'Walkover', earlierSheet:'Earlier match sheet', evidenceExport:'Download evidence links (JSON)',
 repeatNote:'The final schedule records a walkover. The attached sheet repeats all four pairings and every game score from the earlier fixture. The archive counts only the earlier meeting and keeps these references for review.'
});
Object.assign(dictionary.el,{
 groupNote:'Το πρόγραμμα αναφέρει σκορ, όμως ο τελικός πίνακας του ομίλου σημειώνει W.O. και δεν προσμετρά τους αγώνες. Το αρχείο τους εξαιρεί από τα στατιστικά.',
 groupTable:'Πίνακας ομίλου', walkoverTab:'Άνευ αγώνα', earlierSheet:'Προηγούμενο φύλλο αγώνα', evidenceExport:'Λήψη συνδέσμων τεκμηρίωσης (JSON)',
 repeatNote:'Η συνάντηση κατακυρώθηκε άνευ αγώνα. Το φύλλο αγώνα επαναλαμβάνει και τα τέσσερα ζευγάρια και όλα τα σκορ των σετ της προηγούμενης συνάντησης. Το αρχείο προσμετρά μόνο την προηγούμενη συνάντηση και διατηρεί τις παραπομπές για έλεγχο.'
});
function walkoverPanel(review,player){
 const team=review.reason==='probable_duplicate';
 const results=team?[]:review.results.filter(r=>!player||[r.player1_id,r.player2_id].includes(player));
 if(player&&!results.length)return '';
 const event=id=>link('#event/'+encodeURIComponent(id),getEvent(id).name);
 const side=id=>link('#player/'+encodeURIComponent(id),getPlayer(id).name);
 const title=team?'walkoverTab':'historyTab';
 const action=player?event(review.event_id):`<a class="text-link" download="${esc(review.event_id)}-walkovers.json" href="data:application/json;charset=utf-8,${encodeURIComponent(JSON.stringify(review))}">${esc(t(team?'evidenceExport':'historyExport'))}</a>`;
 const intro=`<p>${esc(t(team?'repeatNote':'groupNote'))}</p><p>${action}</p>`;
 if(team){
  const pair=review.clubs.map(id=>link('#club/'+encodeURIComponent(id),getClub(id).name)).join(' – ');
  const refs=review.references.map(r=>`<li data-reference-id="${esc(r.id)}">${esc(r.id)} → ${esc(r.original_id)}</li>`).join('');
  return `${intro}<article class="white-panel"><h4>${datefmt(review.date)} · ${pair} · W.O. ${review.official.join('–')}</h4><p>${external(review.schedule,t('historySchedule'))} · ${external(review.sheet,t('historySheet'))}</p><p>${datefmt(review.original_date)} · ${event(review.original_event)} · ${external(review.original_sheet,t('earlierSheet'))}</p><ol>${refs}</ol></article>`;
 }
 const rows=results.map(r=>`<article class="white-panel" data-history-id="${esc(r.id)}"><h4>${playday(r.date,review.event_id)} · ${esc(r.category)} · W.O.</h4><p>${side(r.player1_id)} <strong>${r.score1}–${r.score2}</strong> ${side(r.player2_id)} <span class="smallmuted">(${r.games.map(g=>g.join('–')).join(', ')})</span></p><p>${external(r.source_url,t('historySchedule'))} · ${external(r.matrix_url,t('groupTable'))}</p></article>`).join('');
 return player?`<details class="white-panel"><summary>${esc(t(title))} · ${results.length}</summary>${intro}${rows}</details>`:intro+rows;
}

// Titles are listed newest first, by the day their competition ended.
const eventDay=id=>{const e=getEvent(id);return e.end_date||e.start_date||'';};
const newestTitles=rows=>[...rows].sort((a,b)=>eventDay(b.event).localeCompare(eventDay(a.event))||getEvent(a.event).name.localeCompare(getEvent(b.event).name,'el')||byCategory(a.category,b.category));
const titleRow=(lead,main,under)=>`<li class="winner-row"><span class="winner-lead">${lead}</span><div class="winner-main">${main}${under?`<div class="listmeta">${under}</div>`:''}</div></li>`;
const titleEvent=r=>link('#event/'+encodeURIComponent(r.event),getEvent(r.event).name,'listname');
// A competition's winners, one line per category that has one. A category without a line has no
// winner that the results name; the note says so.
function winnersPanel(id){
 const rows=[...(winnersByEvent.get(id)||[])].sort((a,b)=>byCategory(a.category,b.category));
 if(!rows.length)return '';
 return `<section class="white-panel winners-panel"><h3>${esc(t('winnersTitle'))}</h3><ul class="winner-list" role="list">${rows.map(r=>titleRow(esc(r.category),digestPlayer(r.player),r.club?link('#club/'+encodeURIComponent(r.club),getClub(r.club).name):'')).join('')}</ul><p class="source-note">${esc(t('winnersNote'))}</p></section>`;
}
// An athlete's page can be thirty phone screens long. On a phone its long lists start with their
// first rows and a button for the rest (.clip in src/style.css); a wider screen shows every row and
// no button. Every row is in the page either way. Which lists are open is kept in state.profileAll,
// so a redraw does not close them and Back finds them as they were left.
const CLIP_KEYS=['titles','events','history','doubles'],TITLES_KEPT=5,EVENTS_KEPT=8,HISTORY_KEPT=15,DOUBLES_KEPT=6;
const clipOpen=key=>String(state.profileAll||'').split(' ').includes(key);
const clipRows=(rows,keep)=>rows.map((r,i)=>i<keep?r:r.replace(/^<(tr|li)\b/,'<$1 data-extra'));
const clip=(key,html,total,keep,label='showAll')=>total<=keep?html:clipOpen(key)?`<div data-clip="${key}">${html}</div>`:`<div class="clip" data-clip="${key}">${html}<button type="button" class="ghost-btn small clip-more" data-show-all="${key}">${esc(t(label))} · ${total}</button></div>`;
// A section of the page gets a name to jump to: on its own first element, so nothing is wrapped.
const tagId=(html,id)=>html.replace(/^<(section|div) class="([^"]*)"/,`<$1 class="$2" id="${id}"`);
function playerTitles(id){
 const rows=newestTitles(titlesByPlayer.get(id)||[]);
 if(!rows.length)return '';
 const list=`<ul class="winner-list dated" role="list">${clipRows(rows.map(r=>titleRow(datefmt(eventDay(r.event)),titleEvent(r),[esc(r.category),r.club?esc(getClub(r.club).name):''].filter(Boolean).join(' · '))),TITLES_KEPT).join('')}</ul>`;
 return `<section class="white-panel winners-panel" id="sec-titles"><h3>${esc(t('titlesTitle'))} · ${rows.length}</h3>${clip('titles',list,rows.length,TITLES_KEPT)}<p class="source-note">${esc(t('titlesNote'))}</p></section>`;
}
function clubTitles(rows){
 if(!rows.length)return '';
 return `<div class="section-header"><h3>${esc(t('clubTitlesTitle'))} · ${rows.length}</h3></div><div class="white-panel winners-panel"><ul class="winner-list dated" role="list">${newestTitles(rows).map(r=>titleRow(datefmt(eventDay(r.event)),digestPlayer(r.player),`${esc(r.category)} · ${link('#event/'+encodeURIComponent(r.event),getEvent(r.event).name)}`)).join('')}</ul></div><p class="source-note">${esc(t('clubTitlesNote'))}</p>`;
}
function eventPage(id){
 const e=eventById.get(id);if(!e)return notFound();
 const kind=eventKind(e),all=matchesByEvent.get(id)||[];
 const cats=[...new Set(all.map(m=>m.category).filter(Boolean))].sort((a,b)=>a.localeCompare(b,'el'));
 if(state.eventCategory!=='all'&&!cats.includes(state.eventCategory))state.eventCategory='all';
 const inCat=all.filter(m=>state.eventCategory==='all'||m.category===state.eventCategory);
 const fs=db.fixtures.filter(f=>f.event_id===id),ds=(db.doubles||[]).filter(m=>m.event_id===id);
 const summary=eventSummary(inCat),completed=all.filter(m=>m.status==='completed');
 const st=db.standings.filter(r=>r.event_id===id);
 const history=db.historical?.event_id===id?db.historical:null;
 const review=db.walkovers?.[id];
 const tabs=[['standings',st.length],['players',summary.length],['matches',all.length],['doubles',ds.length],['fixtures',fs.length],[review?.references?'walkoverTab':'historyTab',review?(review.results?.length||1):history?.fixtures.reduce((n,f)=>n+f.results.length,0)]].filter(([key,n])=>n||key==='matches');
 const tab=tabs.some(([key])=>key===state.eventTab)?state.eventTab:st.length?'standings':summary.length?'players':'matches';
 // A scheduled competition of which the archive holds nothing yet shows no tabs, filters or counts
 // of zero, only the note that nothing is imported. Any row that arrives brings the tabs back.
 const bare=isPlanned(e)&&!all.length&&!st.length&&!fs.length&&!ds.length;
 const dates=e.start_date&&e.end_date&&e.start_date!==e.end_date?`${datefmt(e.start_date)} – ${datefmt(e.end_date)}`:datefmt(e.start_date||e.end_date);
 const catFilter=cats.length>1&&(tab==='players'||tab==='matches')?`<label for="event-category">${esc(t('category'))}</label><select id="event-category" class="control"><option value="all">${esc(t('allCategories'))}</option>${cats.map(c=>`<option value="${esc(c)}" ${c===state.eventCategory?'selected':''}>${esc(c)}</option>`).join('')}</select>`:'';
 let body='';
 if(bare)body=empty('noMatches');
 else if(tab==='standings')body=standingsTables(st);
 else if(tab==='players'){const page=paginate(summary);body=`${catFilter?`<div class="filters">${catFilter}</div>`:''}<div class="player-list is-event"><div class="list-cols" aria-hidden="true"><span></span><span>${esc(t('name'))}</span><span class="num">${esc(t('record'))}</span><span></span></div>${page.rows.map(eventPlayerRow).join('')}</div>${page.controls}`;}
 else if(tab==='matches'){
  const phases=[...new Set(all.map(m=>m.phase||'league'))];
  const ms=inCat.filter(m=>(state.phaseFilter==='all'||(m.phase||'league')===state.phaseFilter)&&(!state.eventPlayer||m.player1_id===state.eventPlayer||m.player2_id===state.eventPlayer));
  const page=paginate(ms);
  body=`<div class="filters">${phases.length>1||phases[0]!=='league'?`<label for="phase-filter">${esc(t('singlesPhase'))}</label><select id="phase-filter" class="control"><option value="all">${esc(t('allPhases'))}</option>${phases.map(p=>`<option value="${esc(p)}" ${p===state.phaseFilter?'selected':''}>${esc(t(p))}</option>`).join('')}</select>`:''}${catFilter}${state.eventPlayer?`<button type="button" class="chip active" data-event-player="">${esc(getPlayer(state.eventPlayer).name)} ✕</button>`:''}<span class="smallmuted">${ms.length} ${esc(t('matchesShort'))}</span></div>${page.rows.length?`<div class="match-list">${page.rows.map(matchEntry).join('')}</div>`:empty('noMatches')}${page.controls}`;
 }
 else if(tab==='doubles')body=doublesTable(ds);
 else if(tab==='historyTab'||tab==='walkoverTab')body=review?walkoverPanel(review):historyPanel(history);
 else body=matrixTab(fs,st);
 return `<main class="container main">${crumb([['home',t('home')],['events',t('events')],['event/'+id,e.name]])}<div class="detailhead"><div class="detailhead-top"><div class="detail-title-area"><span class="kicker">${esc(t(isPlanned(e)?plannedKey(e):'kind_'+kind))} · ${esc(e.season)}</span><h1 class="title-detail">${eventName(e)}</h1><div class="detail-chips">${isPlanned(e)?plannedTag(e):kindTag(e)}<span>◷ ${dates}</span><span>⌖ ${esc(venueParts(e.region).venue||'—')}</span>${isPlanned(e)&&venueParts(e.region).note?`<span>${esc(venueParts(e.region).note)}</span>`:''}</div><div class="proof">✓ ${esc(t(e.source_status==='legacy_not_in_current_catalog'?'legacy':'verified'))} · TTScore</div></div><div>${external(e.source_url,t('viewSource'))}</div></div></div>${isPlanned(e)?'':`<div class="results-grid${fs.length||ds.length?'':' cols-2'}"><div class="metric"><span>${esc(t('individualMatches'))}</span><strong>${completed.length}</strong></div><div class="metric"><span>${esc(t('players'))}</span><strong>${eventSummary(all).length}</strong></div>${fs.length||ds.length?`<div class="metric"><span>${esc(t(fs.length?'clubFixtures':'doubles'))}</span><strong>${fs.length||ds.length}</strong></div>`:''}</div>`}${winnersPanel(id)}${bare?'':`<div class="subtabs" role="tablist">${tabs.map(([key,n])=>`<button type="button" role="tab" id="tab-${key}" class="subtab ${key===tab?'active':''}" aria-selected="${key===tab}">${esc(t(key==='standings'?'standingsTab':key==='players'?'players':key==='matches'?'matchesTab':key==='doubles'?'doubles':['historyTab','walkoverTab'].includes(key)?key:'clubFixtures'))} <span class="tabcount">${n}</span></button>`).join('')}</div>`}${body}${eventCoverageNote(e)}<p class="source-note" style="margin-top:22px">${esc(t('statsNotComplete'))} ${external(e.source_url,t('recordSource'))}</p></main>`;
}
// League tables are the source's own numbers. Position is only an order by its points:
// the source's "#" is a draw slot and it publishes no tie-break, so level teams share a place.
// Table headers; narrow screens swap long column names for the usual one-letter ones
// and hide columns marked optional. A column is a key or [key, optional].
function columnHeads(columns){return columns.map(c=>{const [k,optional]=[].concat(c),short=dictionary[state.lang][k+'Short'];return `<th scope="col"${optional?' class="opt"':''}>${short?`<span class="th-full">${esc(t(k))}</span><abbr class="th-short" title="${esc(t(k))}">${esc(short)}</abbr>`:esc(t(k))}</th>`;}).join('');}
function standingPlaces(group){
 const started=group.some(r=>r.wins||r.losses||r.disqualified||r.points);
 return new Map(group.map(r=>[r.id,started?1+group.filter(o=>o.points>r.points).length+(group.filter(o=>o.points===r.points).length>1?'=':''):'—']));
}
function standingsTables(rows){
 const head=columnHeads(['rank','team','wins','losses','disq','points']);
 const groups=new Map();
 for(const r of rows){if(!groups.has(r.group_id))groups.set(r.group_id,[]);groups.get(r.group_id).push(r);}
 return [...groups.values()].sort((a,b)=>a[0].category.localeCompare(b[0].category,'el')||a[0].group_id-b[0].group_id).map(g=>{
  const places=standingPlaces(g),started=places.get(g[0].id)!=='—';
  const body=[...g].sort((a,b)=>b.points-a.points||a.slot-b.slot).map(r=>{
   // The second source label is shown only when it says more than the club name
   // (not a cut-off copy or the same name with different punctuation).
   const bare=v=>v.replace(/[^\p{L}\p{N}]/gu,''),other=bare(r.club_name).startsWith(bare(r.team_name))?'':`<div class="smalltext">${esc(r.team_name)}</div>`;
   return `<tr><td><strong>${places.get(r.id)}</strong></td><td>${clubById.has(r.club_id)?link('#club/'+encodeURIComponent(r.club_id),r.club_name):esc(r.club_name)}${other}</td><td>${r.wins}</td><td>${r.losses}</td><td>${r.disqualified}</td><td><strong>${r.points}</strong></td></tr>`;});
  return `<section class="standings-group"><div class="section-header"><h3>${esc(g[0].category)}</h3><span class="smallmuted">${g.length} ${esc(t('teamsShort'))}</span></div><div class="table-wrap"><table><thead><tr>${head}</tr></thead><tbody>${body.join('')}</tbody></table></div><p class="source-note">${started?'':esc(t('standingsEmpty'))+' '}${esc(t('retrieved'))}: ${datefmt(g[0].as_of)} · ${external(g[0].source_url,t('source'))}</p></section>`;
 }).join('')+`<p class="source-note">${esc(t('standingsNote'))}</p>`;
}
// A league's results grid, one for each of the source's groups (the group number in a fixture's
// address, as on club pages): a row for the club the source names first (home), a column for
// the club it names second (away), and in the cell every fixture the archive holds for that
// pairing. The archive records a fixture's clubs, not its teams, so a club that entered two
// teams has one row and a cell can hold several fixtures; they are stacked by date and never
// numbered, because one day's fixtures have no known order. Nothing is totalled or ranked:
// the source publishes its own table (Standings). Under each grid, every club's latest fixture
// days in that group, each day a count of the fixtures won, drawn and lost.
const MATRIX_MIN_CLUBS=3,MATRIX_FORM_DAYS=5;
const fixtureGroup=f=>(String(f.source_url||'').match(/[?&]group=(\d+)/)||[])[1]||'';
const fixtureDecided=f=>f.status==='completed'&&Number.isFinite(f.home_score)&&Number.isFinite(f.away_score);
function matrixGroups(fixtures,standings){
 const lists=new Map();
 for(const f of fixtures){
  // A fixture with a side unnamed fits no cell; it stays in the list below the grids.
  if(!f.home_club_id||!f.away_club_id)continue;
  const id=fixtureGroup(f);
  if(!lists.has(id))lists.set(id,[]);
  lists.get(id).push(f);
 }
 const byName=(a,b)=>String(getClub(a).name).localeCompare(String(getClub(b).name),'el')||String(a).localeCompare(String(b));
 const byDay=(a,b)=>String(a.date||'').localeCompare(String(b.date||''))||String(a.id).localeCompare(String(b.id));
 const groups=[];
 for(const [id,list] of lists){
  const clubs=[...new Set(list.flatMap(f=>[f.home_club_id,f.away_club_id]))].sort(byName);
  // Two clubs are a tie, not a league: their fixtures need no grid.
  if(clubs.length<MATRIX_MIN_CLUBS)continue;
  const table=id?standings.filter(r=>String(r.group_id)===id):[],teams=new Map();
  for(const r of table)if(r.club_id)teams.set(r.club_id,(teams.get(r.club_id)||0)+1);
  groups.push({id,clubs,teams,category:String(table[0]?.category||''),fixtures:[...list].sort(byDay)});
 }
 // Groups the source names come first, by that name; the rest keep the source's numbering.
 return groups.sort((a,b)=>(a.category?0:1)-(b.category?0:1)||a.category.localeCompare(b.category,'el')||Number(a.id)-Number(b.id));
}
// One club's fixture days in a group, oldest first. Only decided fixtures with a date count.
function fixtureDays(fixtures,club){
 const days=new Map();
 for(const f of fixtures){
  const home=f.home_club_id===club,away=f.away_club_id===club;
  if(home===away||!fixtureDecided(f)||!ISO_DAY.test(f.date||''))continue;
  const mine=home?f.home_score:f.away_score,theirs=home?f.away_score:f.home_score;
  const day=days.get(f.date)||{date:f.date,won:0,drawn:0,lost:0};
  day[mine>theirs?'won':mine<theirs?'lost':'drawn']++;days.set(f.date,day);
 }
 return [...days.values()].sort((a,b)=>a.date.localeCompare(b.date));
}
// A day is a count, never a sequence: one fixture shows its letter, several show how many of each.
function fixtureDayChip(day){
 const total=day.won+day.drawn+day.lost,kinds=[['won','matrixW','matrixWon'],['drawn','matrixD','matrixDrawn'],['lost','matrixL','matrixLost']].filter(([k])=>day[k]);
 const short=kinds.map(([k,letter])=>(total>1?day[k]:'')+t(letter)).join(' '),long=kinds.map(([k,,word])=>`${day[k]} ${t(day[k]===1?word:word+'Many')}`).join(', ');
 return `<span class="matrix-day${day.won===total?' won':''}" title="${esc(long)}"><span class="smallmuted">${playday(day.date)}</span><b aria-hidden="true">${esc(short)}</b><span class="sr-only">${esc(long)}</span></span>`;
}
const matrixClub=(g,id)=>(clubById.has(id)?link('#club/'+encodeURIComponent(id),getClub(id).name):esc(getClub(id).name))+(g.teams.get(id)>1?`<span class="smallmuted"> · ${g.teams.get(id)} ${esc(t('teamsShort'))}</span>`:'');
function matrixTable(g,label){
 const cells=new Map();
 for(const f of g.fixtures){const key=f.home_club_id+'\n'+f.away_club_id;if(!cells.has(key))cells.set(key,[]);cells.get(key).push(f);}
 const when=f=>playday(f.date,f.event_id),mark=(f,several)=>{
  const text=esc(`${f.home_score??'—'}–${f.away_score??'—'}`),decided=fixtureDecided(f),css=`matrix-score${decided&&f.home_score>f.away_score?' home':''}`;
  const name=`${esc(getClub(f.home_club_id).name)} ${text} ${esc(getClub(f.away_club_id).name)} · ${when(f)}`;
  // The same test as external(): only a plain https address becomes a link.
  const score=/^https:\/\/[^\s"<>]+$/.test(f.source_url||'')?`<a class="${css}" href="${esc(f.source_url)}" rel="noopener noreferrer" target="_blank" title="${when(f)}" aria-label="${name} · ${esc(t('source'))}">${text}</a>`:`<span class="${css}" title="${when(f)}">${text}</span>`;
  return `<span class="matrix-fixture">${score}${several?`<span class="smallmuted">${when(f)}</span>`:''}${decided?'':`<span class="smallmuted">${esc(t(f.status))}</span>`}</span>`;
 };
 const head=g.clubs.map((id,i)=>`<th scope="col"><span aria-hidden="true" title="${esc(getClub(id).name)}">${i+1}</span><span class="sr-only">${esc(getClub(id).name)}</span></th>`).join('');
 const rows=g.clubs.map((home,i)=>{
  return `<tr><th scope="row"><span class="matrix-n" aria-hidden="true">${i+1}</span>${matrixClub(g,home)}</th>${g.clubs.map(away=>{
   const list=cells.get(home+'\n'+away)||[];
   return `<td${home===away?' class="matrix-self"':''}>${list.map(f=>mark(f,list.length>1)).join('')}</td>`;}).join('')}</tr>`;});
 return `<div class="table-wrap matrix-wrap" tabindex="0" role="region" aria-label="${esc(label)}"><table class="matrix"><caption class="sr-only">${esc(t('matrixCaption'))}</caption><thead><tr><th scope="col" class="matrix-corner">${esc(t('matrixCorner'))}</th>${head}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
}
function matrixForm(g){
 const rows=g.clubs.map(id=>{
  const days=fixtureDays(g.fixtures,id).slice(-MATRIX_FORM_DAYS).reverse();
  return days.length?`<tr><th scope="row">${matrixClub(g,id)}</th><td><div class="matrix-days">${days.map(fixtureDayChip).join('')}</div></td></tr>`:'';}).filter(Boolean);
 return rows.length?`<div class="table-wrap matrix-form"><table><caption class="sr-only">${esc(t('matrixFormCaption'))}</caption><thead><tr><th scope="col">${esc(t('club'))}</th><th scope="col">${esc(t('matrixFormHead'))}</th></tr></thead><tbody>${rows.join('')}</tbody></table></div>`:'';
}
// The Team fixtures tab of a competition: its grids, then the full list as before.
function matrixTab(fixtures,standings){
 const groups=matrixGroups(fixtures,standings);
 if(!groups.length)return fixturesTable(fixtures);
 const unnamed=groups.filter(g=>!g.category).length;let n=0;
 const sections=groups.map(g=>{
  // A group the source does not name is told apart by its place among this page's grids only.
  const label=t('matrixTitle')+(g.category?' · '+g.category:unnamed>1?` · ${++n}/${unnamed}`:'');
  // What the source's table says about teams explains a full cell best; without it the note stays general.
  const pairs=new Set(g.fixtures.map(f=>f.home_club_id+'\n'+f.away_club_id)).size,note=[...g.teams.values()].some(v=>v>1)?'matrixTeamsNote':pairs<g.fixtures.length?'matrixSeveralNote':'';
  return `<section class="matrix-group"><div class="section-header"><h3>${esc(label)}</h3><span class="smallmuted">${g.clubs.length} ${esc(t('matrixClubs'))} · ${g.fixtures.length} ${esc(t('matrixFixtures'))}</span></div>${matrixTable(g,label)}${note?`<p class="source-note">${esc(t(note))}</p>`:''}${matrixForm(g)}</section>`;});
 // The form note belongs to the form tables: a page whose fixtures have no dated result has neither.
 return `<p class="source-note matrix-note">${esc(t('matrixNote'))}</p>${sections.join('')}${sections.some(s=>s.includes('class="table-wrap matrix-form"'))?`<p class="source-note matrix-note">${esc(t('matrixFormNote'))}</p>`:''}<div class="section-header"><h3>${esc(t('clubFixtures'))} · ${fixtures.length}</h3></div>${fixturesTable(fixtures)}`;
}
function rosterPage(kind){const isPlayer=kind==='players';const data=isPlayer?db.players:db.clubs;const title=isPlayer?t('allPlayers'):t('allClubs');const page=paginate(data.filter(v=>searchHit(v,state.query)).sort((a,b)=>a.name.localeCompare(b.name,'el')));const list=page.rows;return `<main class="container main">${crumb([['home',t('home')],[kind,t(kind)]])}${sectionSwitch(kind)}<div class="paneltop"><div><span class="kicker">${esc(t('archive'))}</span><h1 class="pagetitle">${esc(title)}</h1></div></div>${statusBox()}<div class="filters"><label class="sr-only" for="search-roster">${esc(t('search'))}</label><input class="control" type="search" id="search-roster" placeholder="${esc(t('search'))}" value="${esc(state.query)}"></div>${list.length?`<div class="cards">${list.map(v=>`<a href="#${isPlayer?'player':'club'}/${encodeURIComponent(v.id)}" class="${isPlayer?'person-card':'club-card'}"><div class="listmain"><div class="round-icon">${esc((v.name||'?').charAt(0))}</div><div><div class="listname">${esc(v.name)}</div><div class="listmeta">${isPlayer?esc(getClub(v.club_id).name):esc(v.region||'')}</div></div></div></a>`).join('')}</div>`:empty(isPlayer?'noPlayers':'noClubs')}${page.controls}</main>`;}
// Profile breakdown of completed singles in the selected scope. Everything is a count of
// imported matches; ranking positions come from the build's join with official snapshots.
// Form on a profile is counted in whole match days. The source gives a match's date but not
// its time, and neither its numbering nor the knockout draws (which play out every placing)
// tell the order of one day's matches. So nothing here may depend on that order: a day is
// its wins and its defeats, and a run is days in a row without a defeat.
const FORM_DAYS=10,ISO_DAY=/^\d{4}-\d{2}-\d{2}$/;
function matchDays(done,id){
 const days=new Map();
 for(const m of done){
  if(!ISO_DAY.test(m.date||''))continue;
  const day=days.get(m.date)||{date:m.date,won:0,lost:0,events:new Set()};
  day[m.winner_id===id?'won':'lost']++;day.events.add(m.event_id);days.set(m.date,day);
 }
 return [...days.values()].sort((a,b)=>a.date.localeCompare(b.date));
}
// The runs of days without a defeat, oldest first, and the one still standing at the newest day.
function unbeatenRuns(days){
 const runs=[];let run=null;
 for(const day of days){
  if(day.lost){run=null;continue;}
  if(!run)runs.push(run={from:day.date,days:0,won:0});
  run.days++;run.won+=day.won;run.to=day.date;
 }
 return {runs,latest:run};
}
function formPanel(done,id){
 const days=matchDays(done,id);if(!days.length)return '';
 const shown=days.slice(-FORM_DAYS).reverse(),{runs,latest}=unbeatenRuns(days);
 const longer=(a,b)=>b.days-a.days||b.won-a.won||b.from.localeCompare(a.from),best=[...runs].sort(longer)[0];
 const chip=day=>{
  const css=`form-day${day.lost?'':' unbeaten'}`,only=day.events.size===1?[...day.events][0]:'',body=`<span class="smallmuted">${playday(day.date,only)}</span><b>${day.won}–${day.lost}</b>`;
  return only?`<a class="${css}" href="#event/${encodeURIComponent(only)}" title="${esc(getEvent(only).name)}">${body}</a>`:`<span class="${css}">${body}</span>`;
 };
 const count=(n,one,many)=>`<b>${n}</b> ${esc(t(n===1?one:many))}`;
 const row=(label,dates,value)=>`<div class="stat-row"><span>${esc(t(label))}${dates?`<span class="smallmuted form-span">${dates}</span>`:''}</span><span>${value}</span></div>`;
 const run=(label,r)=>row(label,playspan(r.from,r.to),`${count(r.days,'formDay','formDays')} · <b>${r.won}</b> ${esc(t('formWins'))}`);
 const won=shown.reduce((n,day)=>n+day.won,0),lost=shown.reduce((n,day)=>n+day.lost,0);
 const rows=[row('formRecord','',`<b>${won}–${lost}</b> <span class="smallmuted">${Math.round(won/(won+lost)*100)}%</span>`)];
 // A run is listed once it holds two wins: one win alone is no run. No run is a row left out,
 // never a zero, and the panel keeps no count of defeats in a row.
 const listed=r=>r&&r.won>1;
 if(listed(latest))rows.push(run(latest===best?'formRunBestLatest':'formRunLatest',latest));
 if(listed(best)&&best!==latest)rows.push(run('formRunBest',best));
 return `<section class="white-panel form-panel"><h3>${esc(t('formTitle'))}</h3><div class="smallmuted">${esc(t('formLatest'))}</div><div class="form-days">${shown.map(chip).join('')}</div>${rows.join('')}<p class="source-note">${esc(t('formNote'))}</p></section>`;
}
function playerInsights(done,id){
 const lines=new Map(),opponents=new Map(),vs={oppHigher:[0,0],oppLower:[0,0],oppLevel:[0,0],oppNone:[0,0]},beaten=[];
 let deciders=[0,0],games=[0,0],ranked=false;
 for(const m of done){
  const first=id===m.player1_id,won=m.winner_id===id,other=first?m.player2_id:m.player1_id;
  if([m.score1,m.score2].every(v=>v!==null&&v!==undefined&&v!=='')){
   const mine=Number(first?m.score1:m.score2),theirs=Number(first?m.score2:m.score1),key=mine+'–'+theirs;
   const line=lines.get(key)||{mine,theirs,count:0};line.count++;lines.set(key,line);
   games[0]+=mine;games[1]+=theirs;
   if(mine+theirs===(m.best_of||5))deciders[won?0:1]++;
  }
  const o=opponents.get(other)||{id:other,played:0,won:0};o.played++;if(won)o.won++;opponents.set(other,o);
  const c=db.matchRanks.get(m.id),mine=c?(first?c.first:c.second):null,theirs=c?(first?c.second:c.first):null;
  if(c)ranked=true;
  vs[mine!=null&&theirs!=null?(theirs<mine?'oppHigher':theirs>mine?'oppLower':'oppLevel'):'oppNone'][won?0:1]++;
  if(won&&theirs!=null)beaten.push({m,other,position:theirs,category:c.category,score:first?`${m.score1}–${m.score2}`:`${m.score2}–${m.score1}`});
 }
 const record=([w,l])=>`<span><b>${w}–${l}</b>${w+l?` <span class="smallmuted">${Math.round(w/(w+l)*100)}%</span>`:''}</span>`;
 const row=(label,value)=>`<div class="stat-row"><span>${label}</span>${value}</div>`;
 const scoreRows=[...lines.values()].sort((a,b)=>(b.mine>b.theirs)-(a.mine>a.theirs)||(a.mine>a.theirs?a.theirs-b.theirs:b.mine-a.mine)).map(l=>row(`<span class="${l.mine>l.theirs?'won':'lost'}">${l.mine>l.theirs?'✓':'✕'} ${l.mine}–${l.theirs}</span>`,`<b>${l.count}</b>`)).join('');
 const panels=[`<section class="white-panel"><h3>${esc(t('scoreLines'))}</h3>${scoreRows}${row(esc(t('deciders')),record(deciders))}${row(esc(t('gamesRecord')),`<b>${games[0]}–${games[1]}</b>`)}</section>`];
 if(ranked){
  panels.push(`<section class="white-panel"><h3>${esc(t('vsRanking'))}</h3>${Object.entries(vs).filter(([k,v])=>k!=='oppLevel'||v[0]+v[1]).map(([k,v])=>row(esc(t(k)),record(v))).join('')}<p class="source-note">${esc(t('vsRankingNote'))}</p></section>`);
  const best=beaten.sort((a,b)=>a.position-b.position||b.m.date.localeCompare(a.m.date)).slice(0,5);
  panels.push(`<section class="white-panel"><h3>${esc(t('bestWins'))}</h3>${best.length?best.map(b=>row(`<strong>#${b.position}</strong> <span class="smalltext">${esc(b.category)}</span> · ${link('#player/'+encodeURIComponent(b.other),getPlayer(b.other).name)}`,`<span class="smalltext">${esc(b.score)} · ${playday(b.m.date,b.m.event_id)}</span>`)).join('')+`<p class="source-note">${esc(t('bestWinsNote'))}</p>`:`<p class="source-note">${esc(t('noRankedWins'))}</p>`}</section>`);
 }
 const top=[...opponents.values()].sort((a,b)=>b.played-a.played||b.won-a.won||getPlayer(a.id).name.localeCompare(getPlayer(b.id).name,'el')).slice(0,6);
 panels.push(`<section class="white-panel"><h3>${esc(t('topOpponents'))}</h3>${top.map(o=>row(link('#player/'+encodeURIComponent(o.id),getPlayer(o.id).name),record([o.won,o.played-o.won]))).join('')}<p class="source-note">${opponents.size} ${esc(t('opponentsShort'))}</p></section>`);
 panels.push(doublesPartners(id));
 return `<div class="section-header"><h3>${esc(t('insights'))}</h3></div><div class="insight-grid">${formPanel(done,id)}${panels.join('')}</div>`;
}
// Says which other source identities a corrected profile includes (see identity_corrections.py).
function mergedNote(id){const ids=mergedInto('players',id);return ids.length?`<div class="proof">${esc(t('includesRecorded'))} ${esc(ids.map(v=>regNo(v)||t('noRegNo')).join(', '))}</div>`:'';}
// The journey on a profile: the earliest records the archive holds for the athlete, the ranking
// categories listed in, the clubs listed with, and round-number milestones. It counts the whole
// archive, whatever scope is selected below it. What keeps it honest:
// - "First" is the earliest record held here. The archive is incomplete, so it is never a debut.
// - Only match sheets date a club. The past ranking lists were collected later and carry the club
//   the source showed then, so of the lists only each category's newest says where an athlete is
//   listed. Clubs are sets per season, with no order inside one, and "listed with", not a transfer.
//   A line covers seasons in a row that each have a sheet; it never spans a season without one.
// - A milestone is the match day on which the count of matches or wins reached the number: the
//   order of one day's matches is unknown. Nothing here counts defeats.
// - A row that does not fit (no day, no season, an unknown club) is left out. A completed match
//   without a day, or without a winner among its two players, leaves every count open, so then
//   no first match and no milestone is named.
const JOURNEY_MARKS=[50,100,250,500,750,1000,1500,2000],JOURNEY_SEASON=/^\d{4}-\d{2}$/;
let journeyListStart=null;
function journeyPanel(id,matches,ranks){
 const span=(a,b)=>a===b?datefmt(a):`${datefmt(a)} – ${datefmt(b)}`;
 const row=(label,value,under='')=>`<div class="stat-row"><span>${label}${under?`<span class="smallmuted journey-under">${under}</span>`:''}</span><span>${value}</span></div>`;
 const block=(title,rows)=>rows.length?`<div class="journey-block"><h4>${esc(t(title))}</h4>${rows.join('')}</div>`:'';
 const on=(date,events)=>{const only=events.size===1?[...events][0]:'',name=only&&eventById.has(only)?getEvent(only).name:'';return name?`<a class="text-link" href="#event/${encodeURIComponent(only)}" title="${esc(name)}" aria-label="${playday(date,only)} · ${esc(name)}">${playday(date,only)}</a>`:playday(date);};
 const clubLink=club=>link('#club/'+encodeURIComponent(club),getClub(club).name);
 const played=matches.filter(m=>m.status==='completed'&&[m.player1_id,m.player2_id].includes(id));
 const sound=played.every(m=>ISO_DAY.test(m.date||'')&&[m.player1_id,m.player2_id].includes(m.winner_id)),days=sound?matchDays(played,id):[];
 const lists=[...new Set(ranks.map(r=>r.date).filter(d=>ISO_DAY.test(d||'')))].sort();
 if(journeyListStart===null)journeyListStart=(db.meta.ranking_dates?Object.values(db.meta.ranking_dates).flat():db.rankings.map(r=>r.date)).reduce((a,d)=>ISO_DAY.test(d||'')&&(!a||d<a)?d:a,'');
 const firsts=[];
 if(lists.length)firsts.push(row(esc(t('journeyFirstList')),datefmt(lists[0]),lists[0]===journeyListStart?esc(t('journeyArchiveStart')):''));
 if(days.length)firsts.push(row(esc(t('journeyFirstSingle')),on(days[0].date,days[0].events)));
 const pairs=(db.doubles||[]).filter(m=>m.status==='completed'&&[m.player1_id,m.partner1_id,m.player2_id,m.partner2_id].includes(id));
 if(pairs.length&&pairs.every(m=>ISO_DAY.test(m.date||''))){
  const first=pairs.reduce((a,m)=>m.date<a?m.date:a,pairs[0].date);
  firsts.push(row(esc(t('journeyFirstDouble')),on(first,new Set(pairs.filter(m=>m.date===first).map(m=>m.event_id)))));
 }
 const cats=new Map();
 for(const r of ranks){if(!r.category||!ISO_DAY.test(r.date||''))continue;if(!cats.has(r.category))cats.set(r.category,new Set());cats.get(r.category).add(r.date);}
 const catRows=[...cats.keys()].sort(byCategory).map(c=>{const d=[...cats.get(c)].sort();return row(esc(c),`<b>${d.length}</b> ${esc(t(d.length===1?'journeyList':'journeyLists'))}`,span(d[0],d[d.length-1]));});
 // Seasons in a row with the same set of clubs make one run; each club keeps its own match days.
 // A season without a sheet ends the run: a line never spans a season nothing was observed in.
 const seasons=new Map();
 for(const m of played){
  const season=getEvent(m.event_id).season||'',club=m.player1_id===id?m.club1_id:m.club2_id;
  if(!JOURNEY_SEASON.test(season)||!ISO_DAY.test(m.date||'')||!clubById.has(club))continue;
  if(!seasons.has(season))seasons.set(season,new Map());
  const clubs=seasons.get(season);if(!clubs.has(club))clubs.set(club,new Set());clubs.get(club).add(m.date);
 }
 const runs=[];
 for(const season of [...seasons.keys()].sort()){
  const clubs=seasons.get(season),key=[...clubs.keys()].sort().join('|'),last=runs[runs.length-1];
  if(last&&last.key===key&&Number(season.slice(0,4))===Number(last.to.slice(0,4))+1){last.to=season;for(const [club,dates] of clubs)for(const d of dates)last.clubs.get(club).add(d);}
  else runs.push({key,from:season,to:season,clubs:new Map([...clubs].map(([club,dates])=>[club,new Set(dates)]))});
 }
 const clubRows=runs.flatMap(run=>[...run.clubs].sort((a,b)=>b[1].size-a[1].size||getClub(a[0]).name.localeCompare(getClub(b[0]).name,'el')).map(([club,dates])=>row(clubLink(club),esc(run.from===run.to?run.from:`${run.from} – ${run.to}`),`${esc(t('journeySheets'))} · ${dates.size} ${esc(t(dates.size===1?'journeyMatchDay':'journeyMatchDays'))}`)));
 const current=rankingIndex().byPlayer.get(id)||[],listed=[...new Set(current.map(r=>r.club_id).filter(c=>clubById.has(c)))];
 if(listed.length===1)clubRows.push(row(clubLink(listed[0]),datefmt(current.reduce((a,r)=>r.date>a?r.date:a,'')),esc(t('journeyRankClub'))));
 const markRows=[];let total=0,won=0;
 for(const day of days){
  const before=[total,won];total+=day.won+day.lost;won+=day.won;
  for(const mark of JOURNEY_MARKS)for(const [key,was,now] of [['journeyNthMatch',before[0],total],['journeyNthWin',before[1],won]])if(was<mark&&mark<=now)markRows.push(row(esc(t(key).replace('{n}',mark)),on(day.date,day.events)));
 }
 const blocks=block('journeyFirst',firsts)+block('journeyCategories',catRows)+block('journeyClubs',clubRows)+block('journeyMilestones',markRows);
 if(!blocks)return '';
 const notes=[t('journeyNote'),clubRows.length?t('journeyClubNote'):'',markRows.length?t('journeyMarkNote'):''].filter(Boolean).join(' ');
 return `<section class="white-panel journey-panel"><h3>${esc(t('journeyTitle'))}</h3><div class="journey-grid">${blocks}</div><p class="source-note">${esc(notes)}</p></section>`;
}
function playerPage(id){
 const p=playerById.get(id);if(!p)return notFound();
 const allMs=[...(matchesByPlayer.get(id)||[])].sort((a,b)=>b.date.localeCompare(a.date));
 const scopeOf=m=>{const k=eventKind(getEvent(m.event_id));return TEAM_KINDS.includes(k)?'team':k};
 const inScope=m=>state.profileKind==='all'||scopeOf(m)===state.profileKind;
 const ms=allMs.filter(inScope),done=ms.filter(m=>m.status==='completed');
 const wins=done.filter(m=>m.winner_id===id).length,losses=done.length-wins,rate=done.length?Math.round(wins/done.length*100):null;
 const scopeCount=k=>allMs.filter(m=>m.status==='completed'&&(k==='all'||scopeOf(m)===k)).length;
 const ranks=(db.rankingRows||db.rankings).filter(r=>r.player_id===id).sort((a,b)=>b.date.localeCompare(a.date));const latest=ranks[0];
 const bySeason=new Map(),byEvent=new Map();
 for(const m of done){const ev=getEvent(m.event_id),s=ev.season||'—';
  const row=bySeason.get(s)||{events:new Set(),played:0,won:0};row.events.add(m.event_id);row.played++;if(m.winner_id===id)row.won++;bySeason.set(s,row);
  const er=byEvent.get(m.event_id)||{ev,last:m.date,played:0,won:0};er.played++;if(m.winner_id===id)er.won++;if(m.date>er.last)er.last=m.date;byEvent.set(m.event_id,er);}
 const seasonRows=[...bySeason.entries()].sort((a,b)=>b[0].localeCompare(a[0])).map(([s,r])=>`<tr><td>${esc(s)}</td><td>${r.events.size}</td><td>${r.played}</td><td>${r.won}</td><td>${r.played-r.won}</td><td>${Math.round(r.won/r.played*100)}%</td></tr>`);
 const eventRows=[...byEvent.values()].sort((a,b)=>b.last.localeCompare(a.last)).map(r=>`<tr><td>${playday(r.last,r.ev.id)}</td><td>${link('#event/'+encodeURIComponent(r.ev.id),r.ev.name)}<div class="smalltext">${esc(r.ev.season||'')}</div></td><td>${kindTag(r.ev)}</td><td>${r.played}</td><td><span class="score">${r.won}–${r.played-r.won}</span></td></tr>`);
 const page=paginate(ms),pairs=(db.doubles||[]).filter(m=>[m.player1_id,m.partner1_id,m.player2_id,m.partner2_id].includes(id));
 const chart=tagId(rankingSection(ranks),'sec-ranking'),journey=tagId(journeyPanel(id,allMs,ranks),'sec-journey'),titles=playerTitles(id),insights=done.length?tagId(playerInsights(done,id),'sec-insights'):'';
 // Shortcuts to the sections the page has, as buttons: a link's "#" is the page's own address.
 const jumps=[['sec-ranking','jumpRanking',ranks.length],['sec-journey','jumpJourney',journey],['sec-titles','jumpTitles',titles],['sec-insights','jumpInsights',insights],['sec-seasons','jumpSeasons',done.length],['sec-events','jumpEvents',done.length],['sec-history','jumpHistory',ms.length],['sec-doubles','jumpDoubles',pairs.length]].filter(j=>j[2]);
 const jumpRow=jumps.length>2?`<nav class="jump" aria-label="${esc(t('jumpLabel'))}">${jumps.map(([target,key])=>`<button type="button" class="chip" data-jump="${target}">${esc(t(key))}</button>`).join('')}</nav>`:'';
 // The header's club is read from a ranking list (see listedClub). The date is that list's, so the
 // chip names the list and a line under it says what the label is; an athlete without a club gets neither.
 const label=listedClub(p),clubDated=!!(label.id&&label.date);
 const scopes=['all','individual','team'].map(k=>`<button type="button" id="scope-${k}" class="seg-btn ${state.profileKind===k?'active':''}" aria-pressed="${state.profileKind===k}">${esc(t('scope_'+k))} · ${scopeCount(k)}</button>`).join('');
 return `<main class="container main">${crumb([['home',t('home')],['players',t('players')],['player/'+id,p.name]])}<div class="detailhead"><div class="detailhead-top"><div class="profile-head"><div class="avatar big">${esc(initials(p.name))}</div><div class="detail-title-area"><span class="kicker">${esc(identityLabel(id)||t('players'))}</span><h1 class="title-detail">${esc(p.name)}</h1><div class="detail-chips"><span>♧ ${esc(getClub(label.id).name)}${clubDated?' · '+esc(t('clubFromList')).replace('{date}',datefmt(label.date)):''}</span>${latest?`<span>${esc(t('rank'))}: ${seniorFirst(ranks.filter(r=>r.date===latest.date)).map(r=>`#${esc(r.rank)} ${esc(r.category)}`).join(' · ')}${latest.points!=null?' · '+esc(fmtPoints(latest.points))+' '+esc(t('points')):''} · ${datefmt(latest.date)}</span>`:''}</div>${clubDated?`<p class="chip-note">${esc(t('clubLabelNote'))}</p>`:''}${mergedNote(id)}</div></div><div class="head-actions">${followButton('player',id)}<a class="ghost-btn small" href="${esc(h2hHref(id,''))}">${esc(t('compare'))} →</a></div></div></div>${jumpRow}${chart}${journey}${titles}${statusBox(done.length?'statsNotComplete':'noPlayerMatches')}<div class="seg seg-wide" role="group" aria-label="${esc(t('type'))}">${scopes}</div><div class="results-grid"><div class="metric"><span>${esc(t('wins'))}</span><strong>${done.length?wins:'—'}</strong></div><div class="metric"><span>${esc(t('losses'))}</span><strong>${done.length?losses:'—'}</strong></div><div class="metric"><span>${esc(t('winRate'))}</span><strong>${rate===null?'—':rate+'%'}</strong></div></div>${insights}${done.length?`<div class="profile-grid"><section id="sec-seasons"><div class="section-header"><h3>${esc(t('bySeason'))}</h3></div>${dataTable(['season','events','played','wins','losses','winRate'],seasonRows)}</section><section id="sec-events"><div class="section-header"><h3>${esc(t('eventsPlayed'))} · ${byEvent.size}</h3></div>${clip('events',dataTable(['date','events','type','played','record'],clipRows(eventRows,EVENTS_KEPT)),eventRows.length,EVENTS_KEPT)}</section></div>`:''}<div class="section-header" id="sec-history"><h3>${esc(t('playerHistory'))}</h3></div>${clip('history',dataTable(['date','opponent','score','events','source'],clipRows(page.rows.map(m=>matchRow(m,id)),HISTORY_KEPT),'noPlayerMatches'),page.rows.length,HISTORY_KEPT,'showPageRows')}${page.controls}<div class="section-header" id="sec-doubles"><h3>${esc(t('doubles'))}</h3></div>${clip('doubles',doublesTable(pairs,DOUBLES_KEPT),pairs.length,DOUBLES_KEPT)}${state.profileKind==='individual'?'':historyPanel(db.historical,id)}${state.profileKind==='team'?'':Object.values(db.walkovers||{}).map(r=>walkoverPanel(r,id)).join('')}<p class="source-note" style="margin-top:22px">${esc(t('statsNotComplete'))}</p></main>`;
}
// Club overview for one season (or all): the source's league positions, who played
// team matches for the club, and its fixtures seen from the club's side.
function clubPage(id){
 const c=clubById.get(id);if(!c)return notFound();
 const seasonOf=eventId=>getEvent(eventId).season||'';
 const allFixtures=db.fixtures.filter(f=>f.home_club_id===id||f.away_club_id===id);
 const byGroup=new Map();for(const r of db.standings){if(!byGroup.has(r.group_id))byGroup.set(r.group_id,[]);byGroup.get(r.group_id).push(r);}
 const tables=[...byGroup.values()].filter(g=>g.some(r=>r.club_id===id)),squad=db.clubPlayers[id]||[],titles=titlesByClub.get(id)||[];
 const clubSeasons=[...new Set([...allFixtures.map(f=>seasonOf(f.event_id)),...tables.map(g=>seasonOf(g[0].event_id)),...squad.map(r=>seasonOf(r[0])),...titles.map(r=>seasonOf(r.event))].filter(Boolean))].sort().reverse();
 const season=state.clubSeason==='all'||clubSeasons.includes(state.clubSeason)?state.clubSeason:(clubSeasons[0]||'all');
 const inSeason=eventId=>season==='all'||seasonOf(eventId)===season;
 const fs=allFixtures.filter(f=>inSeason(f.event_id)).sort((a,b)=>String(b.date).localeCompare(String(a.date)));
 const beat=f=>f.home_club_id===id?f.home_score>f.away_score:f.away_score>f.home_score;
 const done=fs.filter(f=>f.status==='completed'),wins=done.filter(beat).length,draws=done.filter(f=>f.home_score===f.away_score).length;
 const tally=list=>{const d=list.filter(f=>f.status==='completed');return d.length?`${d.filter(beat).length}–${d.length-d.filter(beat).length}`:'—';};
 const groupOf=f=>(String(f.source_url||'').match(/[?&]group=(\d+)/)||[])[1]||'';
 const entries=[],listed=new Set();
 for(const g of tables){if(!inSeason(g[0].event_id))continue;const places=standingPlaces(g);
  g.filter(r=>r.club_id===id).forEach((r,i)=>{listed.add(r.event_id);entries.push({event:getEvent(r.event_id),label:r.category,r,place:places.get(r.id),teams:g.length,archive:i?'':tally(fs.filter(f=>f.event_id===r.event_id&&groupOf(f)===r.group_id))});});}
 for(const eventId of new Set(fs.map(f=>f.event_id)))if(!listed.has(eventId))entries.push({event:getEvent(eventId),label:'',r:null,archive:tally(fs.filter(f=>f.event_id===eventId))});
 entries.sort((a,b)=>String(b.event.season||'').localeCompare(String(a.event.season||''))||String(b.event.start_date||'').localeCompare(String(a.event.start_date||''))||a.label.localeCompare(b.label,'el'));
 const clubTable=(columns,rows)=>`<div class="table-wrap club-table"><table><thead><tr>${columnHeads(columns)}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
 const competitionRows=entries.map(e=>{const under=[season==='all'?e.event.season:'',e.label].filter(Boolean).join(' · ');
  return `<tr><td>${link('#event/'+encodeURIComponent(e.event.id),e.event.name)}${under?`<div class="smalltext">${esc(under)}</div>`:''}</td><td>${e.r?`<strong>${esc(e.place)}</strong><span class="smallmuted"> / ${e.teams}</span>`:'—'}</td><td class="opt">${e.r?e.r.wins:'—'}</td><td class="opt">${e.r?e.r.losses:'—'}</td><td class="opt">${e.r?e.r.disqualified:'—'}</td><td>${e.r?`<strong>${e.r.points}</strong>`:'—'}</td><td>${esc(e.archive)}</td></tr>`;});
 const people=new Map();
 for(const [eventId,pid,played,won] of squad){if(!inSeason(eventId))continue;const o=people.get(pid)||{id:pid,events:new Set(),played:0,won:0};o.events.add(eventId);o.played+=played;o.won+=won;people.set(pid,o);}
 const playerRows=[...people.values()].sort((a,b)=>b.played-a.played||b.won-a.won||getPlayer(a.id).name.localeCompare(getPlayer(b.id).name,'el')).map(o=>`<tr><td>${link('#player/'+encodeURIComponent(o.id),getPlayer(o.id).name)}</td><td class="opt">${o.events.size}</td><td>${o.played}</td><td><span class="score">${o.won}–${o.played-o.won}</span></td><td class="opt">${Math.round(o.won/o.played*100)}%</td></tr>`);
 const page=paginate(fs);
 const fixtureRows=page.rows.map(f=>{const home=f.home_club_id===id,mine=home?f.home_score:f.away_score,theirs=home?f.away_score:f.home_score,other=home?f.away_club_id:f.home_club_id,played=f.status==='completed';
  return `<tr><td>${playday(f.date,f.event_id)}</td><td>${link('#club/'+encodeURIComponent(other),getClub(other).name)}</td><td><span class="score ${played&&mine!==theirs?(beat(f)?'win':'loss'):''}">${played?(beat(f)?'✓ ':mine===theirs?'':'✕ '):''}${mine??'—'}–${theirs??'—'}</span>${played?'':`<div class="smalltext">${esc(t(f.status))}</div>`}</td><td>${link('#event/'+encodeURIComponent(f.event_id),getEvent(f.event_id).name)}</td><td>${external(f.source_url,t('source'))}</td></tr>`;});
 // Listed athletes: everyone whose club label (see listedClub) is this club, in the order of the latest
 // official ranking. The label is read from a ranking list and is the same whatever season is chosen above,
 // so the heading and its note say it is neither a roster of that season nor a membership record.
 // The note names the team-players section only when the page draws it for the season chosen.
 const index=rankingIndex(),latestRow=p=>(index.byPlayer.get(p.id)||[])[0];
 const roster=db.players.filter(p=>listedClub(p).id===id).sort((a,b)=>{const x=latestRow(a),y=latestRow(b);return (x?0:1)-(y?0:1)||(x&&y?byCategory(x.category,y.category)||x.rank-y.rank:0)||a.name.localeCompare(b.name,'el');});
 const seasonFilter=clubSeasons.length?`<div class="filters"><label for="club-season">${esc(t('season'))}</label><select id="club-season" class="control"><option value="all" ${season==='all'?'selected':''}>${esc(t('allSeasons'))}</option>${clubSeasons.map(v=>`<option value="${esc(v)}" ${v===season?'selected':''}>${esc(v)}</option>`).join('')}</select></div>`:'';
 return `<main class="container main">${crumb([['home',t('home')],['clubs',t('clubs')],['club/'+id,c.name]])}<div class="detailhead"><div class="detailhead-top"><div><span class="kicker">${esc(t('clubs'))}</span><h1 class="title-detail">${esc(c.name)}</h1><p>${esc(c.region||'')}</p>${c.aliases?`<div class="proof">${esc(t('alsoWritten'))}: ${esc(c.aliases.split('|').join(' · '))}</div>`:''}</div><div class="head-actions">${followButton('club',id)}</div></div></div>${statusBox()}${seasonFilter}<h3>${esc(t('fixtureStats'))}</h3><div class="results-grid"><div class="metric"><span>${esc(t('wins'))}</span><strong>${wins}</strong></div><div class="metric"><span>${esc(t('losses'))}</span><strong>${done.length-wins-draws}</strong></div><div class="metric"><span>${esc(t('draws'))}</span><strong>${draws}</strong></div></div>${competitionRows.length?`<div class="section-header"><h3>${esc(t('scope_team'))} · ${competitionRows.length}</h3></div>${clubTable(['events','rank',['wins',1],['losses',1],['disq',1],'points','inArchive'],competitionRows)}<p class="source-note">${esc(t('clubNote'))}</p>`:''}${playerRows.length?`<div class="section-header"><h3>${esc(t('teamPlayers'))} · ${playerRows.length}</h3></div>${clubTable(['name',['events',1],'played','record',['winRate',1]],playerRows)}<p class="source-note">${esc(t('teamPlayersNote'))}</p>`:''}${clubTitles(titles.filter(r=>inSeason(r.event)))}<div class="section-header"><h3>${esc(t('clubFixtures'))} · ${fs.length}</h3></div>${dataTable(['date','opponent','score','events','source'],fixtureRows,'noFixtures')}${page.controls}<div class="section-header"><h3>${esc(t('listedAthletes'))} · ${roster.length}</h3></div>${roster.length?`<p class="source-note listed-note">${esc(t('listedAthletesNote'))}${clubSeasons.length?' '+esc(playerRows.length?t('listedAthletesSeason').replace('{section}',t('teamPlayers')):t('listedAthletesSeasonOnly')):''}</p><div class="white-panel">${roster.map(p=>{const r=latestRow(p);return `<div class="listrow"><div class="listmain"><div class="round-icon">${esc(p.name.charAt(0))}</div><div><div class="listname">${esc(p.name)}</div>${r?`<div class="listmeta">#${esc(r.rank)} ${esc(r.category)}${r.points!=null?' · '+esc(fmtPoints(r.points))+' '+esc(t('points')):''}</div>`:''}</div></div>${link('#player/'+encodeURIComponent(p.id),t('view')+' →')}</div>`;}).join('')}</div>`:empty('noPlayers')}</main>`;
}
// Movement since the category's previous list: places up or down, unchanged, or a new entry.
// Nothing is shown for a category's first list.
function rankMove(r){
 const prev=r.previous_rank;if(prev==null)return '';
 const el=state.lang==='el',d=prev?prev-r.rank:0,n=Math.abs(d);
 const [cls,mark,say]=!prev?['new',el?'ΝΕΟΣ':'NEW',el?'Νέα είσοδος στη λίστα':'New in this list']
  :!d?['same','=',el?'Ίδια θέση με την προηγούμενη λίστα':'Same place as in the previous list']
  :[d>0?'up':'down',(d>0?'▲':'▼')+n,el?`${n} ${n===1?'θέση':'θέσεις'} ${d>0?'πάνω':'κάτω'} από την προηγούμενη λίστα (#${prev})`:`${d>0?'Up':'Down'} ${n} ${n===1?'place':'places'} since the previous list (#${prev})`];
 return `<span class="move ${cls}" title="${esc(say)}"><span aria-hidden="true">${mark}</span><span class="sr-only">${esc(say)}</span></span>`;
}
// The date picker names the date of the lists shown: the newest lists normally share one date, so the
// first choice carries it and no row repeats it. Only where the categories shown end on different
// dates does that choice read "latest per category", and each row then says which date its list has.
// The newest dates come from the lists the page holds from the start, never from a list fetched later.
function rankingsPage(){const hosted=db.meta.ranking_dates;const cats=sortCategories(hosted?Object.keys(hosted):new Set(db.rankings.map(r=>r.category)));
 // One category at a time, named only by the picker: the first one unless another is chosen.
 const cat=cats.includes(state.rankCategory)?state.rankCategory:cats[0];const inCat=c=>c===cat;const pool=state.rankDate!=='latest'&&db.rankingRows?db.rankingRows:db.rankings;const data=pool.filter(r=>inCat(r.category));const datesByCat=new Map();for(const r of data){const last=datesByCat.get(r.category);if(!last||last<r.date)datesByCat.set(r.category,r.date)}const dates=[...new Set(hosted?Object.entries(hosted).filter(([c])=>inCat(c)).flatMap(([,d])=>d):db.rankings.filter(r=>inCat(r.category)).map(r=>r.date))].sort().reverse();const newest=new Set(cats.filter(inCat).map(c=>rankingIndex().latestDate.get(c)).filter(Boolean));const shared=newest.size===1?[...newest][0]:'';const rows=data.filter(r=>(state.rankDate==='latest'?datesByCat.get(r.category)===r.date:r.date===state.rankDate)&&rankingHit(r)).sort((a,b)=>a.rank-b.rank);const page=paginate(rows);const current=page.rows;
 // Each athlete's club sits under the name and the archive's wins and losses close the row.
 // A list that a newer one has replaced shows the club its own rows carry, as on Athletes.
 const latestOf=rankingIndex().latestDate,pastRow=r=>latestOf.get(r.category)!==r.date;
 const cols=['rank','move','name','points','record'],body=[];
 for(const r of current){
  const p=getPlayer(r.player_id),tot=playerTotals(r.player_id),meta=clubLine(pastRow(r)&&r.club_id?r.club_id:listedClub(p).id,r.player_id);
  body.push(`<tr><td><strong>#${r.rank}</strong></td><td>${rankMove(r)}</td><td>${link('#player/'+encodeURIComponent(r.player_id),p.name)}${meta?`<div class="listmeta">${esc(meta)}</div>`:''}</td><td>${r.points==null?'—':esc(fmtPoints(r.points))}</td><td>${winLoss(tot.played,tot.won)}</td></tr>`);
 }
 const pastNote=current.some(pastRow)?`<p class="source-note rank-note">${esc(t('pastListClubNote'))}</p>`:'';
 return `<main class="container main">${crumb([['home',t('home')],['rankings',t('rankings')]])}<div class="paneltop"><div><span class="kicker">${esc(t('fromSource'))}</span><h1 class="pagetitle">${esc(t('rankings'))}</h1><p>${esc(t('statsNotComplete'))}</p></div></div>${statusBox()}${cats.length?`<div class="filters"><label class="sr-only" for="search-rankings">${esc(t('searchAthlete'))}</label><input class="control" type="search" id="search-rankings" placeholder="${esc(t('searchAthlete'))}" value="${esc(state.query)}"><label for="ranking-category">${esc(t('category'))}:</label><select id="ranking-category" class="control">${cats.map(c=>`<option value="${esc(c)}" ${c===cat?'selected':''}>${esc(c)}</option>`).join('')}</select><label for="ranking-date">${esc(t('rankingDate'))}</label><select id="ranking-date" class="control"><option value="latest">${shared?datefmt(shared):esc(t('latest'))}</option>${dates.filter(d=>d!==shared).map(d=>`<option value="${d}" ${d===state.rankDate?'selected':''}>${datefmt(d)}</option>`).join('')}</select></div>`:''}${state.query.trim()?`<p class="smallmuted" role="status">${rows.length} ${esc(t('rankingMatches'))}</p>`:''}${pastNote}<div class="ranking-table">${dataTable(cols,body,state.query.trim()?'tableEmpty':'noRankings')}</div>${page.controls}</main>`;}
// Athlete search on the Rankings page: name/alias (Greek or Latin) or federation registration number.
function rankingHit(r){const q=state.query.trim();if(!q)return true;return searchHit(getPlayer(r.player_id),q)||(/^\d+$/.test(q)&&r.player_id==='httf-'+q);}
// One side of the comparison: the chosen athlete, or a search whose results are links.
function h2hSide(slot,id,other){
 const href=pick=>slot===1?h2hHref(pick,other):h2hHref(other,pick);
 if(id){const p=getPlayer(id);return `<div class="h2h-side"><div class="h2h-picked"><div class="avatar" aria-hidden="true">${esc(initials(p.name))}</div><div class="player-row-main">${link('#player/'+encodeURIComponent(id),p.name,'listname')}<div class="listmeta">${esc(clubLine(listedClub(p).id,id))}</div></div><a class="ghost-btn small" href="${esc(href(''))}">${esc(t('change'))}</a></div></div>`;}
 const key='h2hQuery'+slot,q=state[key].trim(),label=t(slot===1?'playerOne':'playerTwo');
 // A number alone is also tried as a registration number. Athletes with more matches come first.
 const byReg=/^\d+$/.test(q)?playerById.get(keptId('players','httf-'+q)):null;
 const hits=q?[...(byReg?[byReg]:[]),...db.players.filter(p=>p!==byReg&&searchHit(p,q)).sort((a,b)=>playerTotals(b.id).played-playerTotals(a.id).played||a.name.localeCompare(b.name,'el'))].filter(p=>p.id!==other).slice(0,8):[];
 const results=q?`<div class="h2h-results" role="region" aria-label="${esc(t('results'))}">${hits.length?hits.map(p=>`<a class="search-hit" href="${esc(href(p.id))}"><span class="listname">${esc(p.name)}</span><span class="listmeta">${esc(clubLine(listedClub(p).id,p.id))}</span></a>`).join(''):`<p class="search-none">${esc(t('tableEmpty'))}</p>`}</div>`:'';
 return `<div class="h2h-side"><label class="sr-only" for="h2h-search${slot}">${esc(label)}</label><input class="control" type="search" id="h2h-search${slot}" autocomplete="off" placeholder="${esc(label)}: ${esc(t('nameOrReg'))}" value="${esc(state[key])}">${results}</div>`;
}
// With one athlete chosen, their most-played opponents are one click away.
function h2hSuggestions(id,first){
 const counts=new Map();
 for(const m of completedForPlayer(id)){const o=m.player1_id===id?m.player2_id:m.player1_id;counts.set(o,(counts.get(o)||0)+1);}
 const top=[...counts.entries()].sort((a,b)=>b[1]-a[1]||getPlayer(a[0]).name.localeCompare(getPlayer(b[0]).name,'el')).slice(0,8);
 return top.length?`<div class="h2h-suggest"><span class="smallmuted">${esc(t('topOpponents'))}</span>${top.map(([o,n])=>`<a class="chip" href="${esc(first?h2hHref(id,o):h2hHref(o,id))}">${esc(getPlayer(o).name)} · ${n}</a>`).join('')}</div>`:'';
}
function h2hPage(){
 const [id1,id2]=h2hIds(),both=id1&&id2&&id1!==id2;
 const meetings=both?completedForPlayer(id1).filter(m=>[m.player1_id,m.player2_id].includes(id2)).sort((a,b)=>b.date.localeCompare(a.date)):[];
 const w1=meetings.filter(m=>m.winner_id===id1).length,w2=meetings.filter(m=>m.winner_id===id2).length;
 const body=both?`<div class="compareline"><span>${esc(getPlayer(id1).name)} · ${w1}</span><span>${w2} · ${esc(getPlayer(id2).name)}</span></div><div class="comparebar"><span style="width:${meetings.length?100*w1/meetings.length:50}%"></span><span style="width:${meetings.length?100*w2/meetings.length:50}%"></span></div>${dataTable(['date','opponent','score','events','source'],meetings.map(m=>matchRow(m,id1)),'noH2H')}`
  :id1&&id2?empty('selectTwo')
  :id1||id2?`${h2hSuggestions(id1||id2,!!id1)}<p class="source-note">${esc(t('h2hPickOther'))}</p>`
  :db.players.length<2?empty('missingPlayers'):`<p class="source-note">${esc(t('h2hHint'))}</p>`;
 return `<main class="container main">${crumb([['home',t('home')],['h2h',t('h2h')]])}<div class="paneltop"><div><span class="kicker">${esc(t('players'))}</span><h1 class="pagetitle">${esc(t('compare'))}</h1><p>${esc(t('statsNotComplete'))}</p></div></div><div class="white-panel"><div class="compare-selects">${h2hSide(1,id1,id2)}<div class="versus">VS</div>${h2hSide(2,id2,id1)}</div>${both?curveInvite([id1,id2],'curveOpenBoth'):''}${body}</div></main>`;
}
// Records (#records, and #records/<season> for one season): the best and the most among the
// completed singles of the archive. The build makes the lists (record_tables in build.py), because
// the hosted page holds no matches: its route loads them as one file, the same for every visitor.
// Every list is of athletes and of what they won: no opponent is named and nothing counts defeats.
// Those level on a record share its place, and the build never cuts a tie (top_places in build.py).
const RECORD_LISTS=['career','wins','perfect','runs','deciders','comebacks'];
const recordsHref=season=>'#records'+(season?'/'+encodeURIComponent(season):'');
const recordTables=()=>{const r=db.records;return r&&r.format==='records-v1'&&r.tables&&typeof r.tables==='object'?r.tables:null;};
// Whether a season has a records page. The hosted page knows it before the lists load, from the build's map of files.
const recordSeasonKnown=season=>Object.prototype.hasOwnProperty.call((db.meta.partitions?db.meta.partitions.records:recordTables())||{},season);
// One list as a panel; nothing at all when it has no row. Within a place the order is by name.
function recordList(kind,rows,season){
 if(kind==='perfect')return perfectList(rows,season);
 if(!Array.isArray(rows))return '';
 const name=r=>String(getPlayer(r[1]).name||''),num=v=>Number(v).toLocaleString(state.lang==='el'?'el-GR':'en-US');
 const count=(n,one,many)=>`<b>${esc(num(n))}</b> ${esc(t(n===1?one:many))}`,wins=n=>count(n,'recWin','recWinsMany');
 // Each date and each count is kept whole, so a narrow screen can stack a run's two counts.
 const part=html=>`<span class="record-part">${html}</span>`,day=v=>part(v);
 const placed=rows.filter(r=>Array.isArray(r)&&r.length>2).sort((a,b)=>a[0]-b[0]||name(a).localeCompare(name(b),'el'));
 if(!placed.length)return '';
 const items=placed.map(r=>{
  const shared=placed.filter(o=>o[0]===r[0]).length>1;
  const meta=kind==='wins'?(season?'':link(recordsHref(r[2]),r[2],'digest-event')):kind==='runs'?playspan(r[4],r[5]).split(' – ').map(day).join(' – '):'';
  const value=kind==='wins'?wins(r[3]):kind==='runs'?`${part(count(r[2],'formDay','formDays'))}<span class="record-sep"> · </span>${part(wins(r[3]))}`:wins(r[2]);
  return `<li class="record-row"><span class="record-place">${esc(r[0])}${shared?'=':''}</span><div class="digest-main">${digestPlayer(r[1])}${meta?`<div class="listmeta">${meta}</div>`:''}</div><div class="digest-value">${value}</div></li>`;
 }).join('');
 return `<section class="white-panel"><h3>${esc(t(kind==='wins'&&season?'recWinsSeason':'rec_'+kind))}</h3><ol class="record-list" role="list">${items}</ol><p class="source-note">${esc(t('rec_'+kind+'_note'))}</p></section>`;
}
// Seasons without a defeat (perfect in the build): [place, player, season, wins], drawn as the wins of a
// season are. The archive's newest season (records.ongoing) may still be in play: on the whole archive
// its rows say "so far", and on its own page the heading does. A copy without the key marks nothing.
function perfectList(rows,season){
 if(!Array.isArray(rows))return '';
 const ongoing=typeof db.records?.ongoing==='string'?db.records.ongoing:null;
 const name=r=>String(getPlayer(r[1]).name||''),num=v=>Number(v).toLocaleString(state.lang==='el'?'el-GR':'en-US');
 const placed=rows.filter(r=>Array.isArray(r)&&r.length>3).sort((a,b)=>a[0]-b[0]||name(a).localeCompare(name(b),'el'));
 if(!placed.length)return '';
 const items=placed.map(r=>{
  const shared=placed.filter(o=>o[0]===r[0]).length>1;
  const meta=season?'':link(recordsHref(r[2]),r[2],'digest-event')+(r[2]===ongoing?` · <span class="record-sofar">${esc(t('recSoFar'))}</span>`:'');
  const value=`<b>${esc(num(r[3]))}</b> ${esc(t(r[3]===1?'recWin':'recWinsMany'))}`;
  return `<li class="record-row"><span class="record-place">${esc(r[0])}${shared?'=':''}</span><div class="digest-main">${digestPlayer(r[1])}${meta?`<div class="listmeta">${meta}</div>`:''}</div><div class="digest-value">${value}</div></li>`;
 }).join('');
 const title=season?(season===ongoing?'recPerfectSoFar':'recPerfectSeason'):'rec_perfect';
 return `<section class="white-panel"><h3>${esc(t(title))}</h3><ol class="record-list" role="list">${items}</ol><p class="source-note">${esc(t('rec_perfect_note'))}</p></section>`;
}
// Reigns at number one (#records only): consecutive ranking lists of one category with the athlete
// first, which the build reads off the official lists (ranking_reigns in build.py) as
// [place, player, category, lists, from, to, still]; `still` marks a reign that reaches the category's
// newest list, which the source keeps changing, so the page says "the newest list" and never "today".
// The positions are those of the Rankings page. The club is the athlete's label (listedClub), never
// one read off a past list, which carries the present club and does not date it. The panel and its
// rows carry classes of their own: the checks of record_tables' lists in tests/smoke.js count those.
// Most tournament titles (title_places in scripts/build.py): [place, athlete, titles], whole archive only.
function titlesList(rows){
 if(!Array.isArray(rows))return '';
 const name=r=>String(getPlayer(r[1]).name||''),num=v=>Number(v).toLocaleString(state.lang==='el'?'el-GR':'en-US');
 const placed=rows.filter(r=>Array.isArray(r)&&r.length>2&&Number.isInteger(r[0])&&r[0]>0&&typeof r[1]==='string'&&playerById.has(r[1])&&Number.isInteger(r[2])&&r[2]>0).sort((a,b)=>a[0]-b[0]||name(a).localeCompare(name(b),'el'));
 if(!placed.length)return '';
 const items=placed.map(r=>`<li class="record-row title-row"><span class="record-place">${esc(r[0])}${placed.filter(o=>o[0]===r[0]).length>1?'=':''}</span><div class="digest-main">${digestPlayer(r[1])}</div><div class="digest-value"><b>${esc(num(r[2]))}</b> ${esc(t(r[2]===1?'recTitle':'recTitles'))}</div></li>`).join('');
 return `<section class="white-panel record-titles"><h3>${esc(t('rec_titles'))}</h3><ol class="record-list" role="list">${items}</ol><p class="source-note">${esc(t('rec_titles_note'))}</p></section>`;
}
function reignList(rows){
 if(!Array.isArray(rows))return '';
 const name=r=>String(getPlayer(r[1]).name||''),num=v=>Number(v).toLocaleString(state.lang==='el'?'el-GR':'en-US');
 const part=html=>`<span class="record-part">${html}</span>`,text=v=>typeof v==='string'&&v.length>0;
 const placed=rows.filter(r=>Array.isArray(r)&&r.length>5&&Number.isInteger(r[0])&&r[0]>0&&text(r[1])&&text(r[2])&&Number.isInteger(r[3])&&r[3]>0&&ISO_DAY.test(r[4])&&ISO_DAY.test(r[5]))
  .sort((a,b)=>a[0]-b[0]||name(a).localeCompare(name(b),'el')||byCategory(a[2],b[2]));
 if(!placed.length)return '';
 const items=placed.map(r=>{
  const shared=placed.filter(o=>o[0]===r[0]).length>1,club=listedClub(getPlayer(r[1])).id;
  const held=[esc(r[2]),clubById.has(club)?esc(getClub(club).name):''].filter(Boolean).join(' · ');
  const span=r[4]===r[5]?part(datefmt(r[4])):`${part(datefmt(r[4]))} – ${part(datefmt(r[5]))}`;
  const still=r[6]===true?` · <span class="reign-still">${esc(t('recReignOn'))}</span>`:'';
  return `<li class="record-row reign-row"><span class="record-place">${esc(r[0])}${shared?'=':''}</span><div class="digest-main">${digestPlayer(r[1])}<div class="listmeta">${held}</div><div class="listmeta">${span}${still}</div></div><div class="digest-value"><b>${esc(num(r[3]))}</b> ${esc(t(r[3]===1?'recList':'recLists'))}</div></li>`;
 }).join('');
 return `<section class="white-panel record-reigns"><h3>${esc(t('rec_reigns'))}</h3><ol class="record-list" role="list">${items}</ol><p class="source-note">${esc(t('rec_reigns_note'))}</p></section>`;
}
// Unbeaten league campaigns (unbeaten_teams in build.py): teams that went through a league group of a
// finished competition without a defeat, by wins. A row is [place, club, team, competition, category,
// season, wins] and carries the team and category itself, because the hosted page holds no standings.
// It names a club's team as the source's table gives it, never an athlete. Within a place, newest season first.
function unbeatenTeamsList(rows,season){
 if(!Array.isArray(rows))return '';
 const str=v=>typeof v==='string'?v:'',num=v=>Number(v).toLocaleString(state.lang==='el'?'el-GR':'en-US');
 const placed=rows.filter(r=>Array.isArray(r)&&r.length>6&&Number.isInteger(r[0])&&str(r[1])&&str(r[2])&&str(r[3])&&Number.isInteger(r[6])&&r[6]>0)
  .sort((a,b)=>a[0]-b[0]||str(b[5]).localeCompare(str(a[5]))||a[2].localeCompare(b[2],'el')||String(getEvent(a[3]).name).localeCompare(String(getEvent(b[3]).name),'el'));
 if(!placed.length)return '';
 const items=placed.map(r=>{
  const shared=placed.filter(o=>o[0]===r[0]).length>1;
  const meta=[link('#event/'+encodeURIComponent(r[3]),getEvent(r[3]).name,'digest-event'),esc(str(r[4])),!season&&str(r[5])?link(recordsHref(r[5]),r[5],'digest-event'):''].filter(Boolean).join(' · ');
  return `<li class="record-row"><span class="record-place">${esc(r[0])}${shared?'=':''}</span><div class="digest-main">${link('#club/'+encodeURIComponent(r[1]),r[2],'listname')}<div class="listmeta">${meta}</div></div><div class="digest-value"><b>${esc(num(r[6]))}</b>–0</div></li>`;
 }).join('');
 return `<section class="white-panel"><h3>${esc(t('rec_unbeaten_teams'))}</h3><ol class="record-list record-teams" role="list">${items}</ol><p class="source-note">${esc(t('rec_unbeaten_teams_note'))}</p></section>`;
}
function recordsPage(){
 const tables=recordTables(),season=hashRoute().id,held=key=>Object.prototype.hasOwnProperty.call(tables,key);
 if(season&&!(recordSeasonKnown(season)&&tables&&held(season)))return notFound();
 const head=`${crumb([['home',t('home')],['records',t('records')],...(season?[['records/'+season,season]]:[])])}<div class="paneltop"><div><span class="kicker">${esc(t('archive'))}</span><h1 class="pagetitle">${esc(t('records'))}${season?' · '+esc(season):''}</h1><p>${esc(t('recordsIntro'))}</p></div></div>`;
 if(!tables||!held(''))return `<main class="container main">${head}${empty('recordsEmpty')}</main>`;
 const seasons=(Array.isArray(db.records.seasons)?db.records.seasons:[]).filter(s=>typeof s==='string'&&s&&held(s));
 const chips=seasons.length?`<nav class="record-seasons" aria-label="${esc(t('season'))}">${['',...seasons].map(s=>`<a class="chip ${s===season?'active':''}" href="${esc(recordsHref(s))}"${s===season?' aria-current="page"':''}>${esc(s||t('allSeasons'))}</a>`).join('')}</nav>`:'';
 const lists=tables[season]||{},panels=RECORD_LISTS.map(kind=>recordList(kind,lists[kind],season)).join('')+(season?'':titlesList(db.records.titles)+reignList(db.records.reigns))+unbeatenTeamsList(lists.unbeaten_teams,season);
 // A run can span seasons and a reign follows the ranking lists, so a season's page says where they are and lists neither.
 const elsewhere=season?`<p class="source-note">${esc(t('recRunsElsewhere'))} ${link('#records',t('allSeasons'))}</p>`:'';
 return `<main class="container main">${head}${chips}${recordNumbers(season)}${panels?`<div class="records-grid">${panels}</div>`:empty('recordsEmpty')}${elsewhere}<p class="source-note">${esc(t('recordsNote'))}</p></main>`;
}
// The archive in numbers, at the top of the records page: counts over the completed singles, with
// no names. The build counts (archive_numbers in build.py) and leaves out a scope or a figure too
// small to tell anything; the page works out the shares. A file without the counts, or with a count
// that is not a whole number, shows no strip or no tile, never a broken one.
// Whole percentages that add up to 100: each share rounded down, the points left over to the largest remainders.
const wholeShares=counts=>{const total=counts.reduce((a,b)=>a+b,0),raw=counts.map(c=>c*100/total),out=raw.map(Math.floor);
 raw.map((v,i)=>[v-out[i],i]).sort((a,b)=>b[0]-a[0]||a[1]-b[1]).slice(0,100-out.reduce((a,b)=>a+b,0)).forEach(([,i])=>out[i]++);return out;};
function recordNumbers(season){
 const all=db.records&&db.records.numbers,n=all&&typeof all==='object'&&Object.prototype.hasOwnProperty.call(all,season)?all[season]:null;
 const whole=v=>Number.isInteger(v)&&v>=0,counts=(v,size)=>Array.isArray(v)&&v.length===size&&v.every(whole);
 if(!n||typeof n!=='object'||!whole(n.games)||!n.games||!whole(n.points))return '';
 const locale=state.lang==='el'?'el-GR':'en-US',num=v=>Number(v).toLocaleString(locale);
 const pct=(part,of,digits)=>new Intl.NumberFormat(locale,{style:'percent',minimumFractionDigits:digits,maximumFractionDigits:digits}).format(part/of);
 const fill=(key,values)=>esc(t(key)).replace(/\{(\w+)\}/g,(m,k)=>k in values?`<b>${esc(values[k])}</b>`:m);
 // A score such as 2–0 is kept on one line.
 const keep=html=>html.replace(/\d+–\d+/g,score=>`<span class="number-part">${score}</span>`);
 const tile=(label,value,sub,wide)=>`<div class="number-tile${wide?' number-wide':''}"><dt>${keep(esc(t(label)))}</dt><dd class="number-value">${value}</dd>${sub?`<dd class="number-sub">${keep(sub)}</dd>`:''}</div>`;
 const perGame=new Intl.NumberFormat(locale,{minimumFractionDigits:1,maximumFractionDigits:1}).format(n.points/n.games);
 const tiles=[tile('numGames',esc(num(n.games))),tile('numPoints',esc(num(n.points)),fill('numPerGame',{n:perGame}))];
 if(whole(n.past_ten)&&n.past_ten<=n.games)tiles.push(tile('numPastTen',esc(pct(n.past_ten,n.games,1)),fill('numGamesCount',{n:num(n.past_ten)})));
 const down=n.from_two_down;
 if(counts(down,2)&&down[1]&&down[0]<=down[1])tiles.push(tile('numFromTwoDown',esc(pct(down[0],down[1],1)),fill('numFromTwoDownOf',{n:num(down[0]),of:num(down[1])})));
 const five=n.best_of_five,played=counts(five,3)?five.reduce((a,b)=>a+b,0):0;
 if(played){const shares=wholeShares(five);
  tiles.push(tile('numBestOfFive',`<span class="number-split">${['3–0','3–1','3–2'].map((score,i)=>`<span class="number-part"><span class="number-score">${score}</span> ${esc(pct(shares[i],100,0))}</span>`).join('')}</span>`,fill('numMatchesCount',{n:num(played)}),true));}
 return `<section class="record-numbers" aria-labelledby="record-numbers-title"><h3 id="record-numbers-title">${esc(t(season?'numTitleSeason':'numTitle'))}</h3><dl class="number-tiles">${tiles.join('')}</dl><p class="source-note">${esc(t('numNote'))}</p></section>`;
}
function coverageRecord(event){
 const c=db.meta.provenance?.coverage||{},id=event.id.replace(/^ttscore-/,'');
 if(c.events?.[id])return c.events[id];
 if(c.leagues?.[id]){const l=c.leagues[id];return {singles:l.singles_imported,doubles:l.doubles_imported||0,fixtures:l.fixtures_imported,issues:l.review_rows||0,phases:['league'],status:l.status};}
 return null;
}
// Results whose own row at the source names no day (data/reviewed-dates.json): how many, and whose day they carry.
function reviewedDaysNote(event){
 const spec=db.meta.provenance?.coverage?.reviewed_dates?.events?.[event.id.replace(/^ttscore-/,'')];
 if(!spec||spec.basis==='printed')return '';
 if(spec.basis==='competition_dates')return ' '+esc(state.lang==='el'?'Η πηγή δεν γράφει ποια ημέρα έγινε κάθε αγώνας· εδώ φαίνονται οι ημερομηνίες της διοργάνωσης, που μετρά ως μία αγωνιστική ημέρα στη φόρμα.'
  :"The source does not say on which day each match was played; the competition's dates are shown, and it counts as one match day in form.");
 const n=spec.days.reduce((sum,part)=>sum+part.games.length,0),own=spec.basis==='notice_by_category';
 return ' '+esc(state.lang==='el'?`Σε ${n} από τους αγώνες η πηγή δεν γράφει ημέρα· εδώ έχουν την ημέρα που δίνει για τη${own?'ν κατηγορία τους':' διοργάνωση'}.`
  :`The source gives no day beside ${n} of the matches; they carry the day it gives for the ${own?'category':'competition'}.`);
}
function eventCoverageNote(event){
 const c=coverageRecord(event),deferred=db.meta.provenance?.coverage?.batch?.deferred?.find(e=>'ttscore-'+e.event===event.id);
 if(c)return `<p class="source-note">${esc(t('checked'))} · ${c.issues||0} ${esc(t('sourceIssues'))}.${c.scope==='available_results'?` ${esc(t('availableThrough'))} ${datefmt(c.snapshot_date)}.`:''}${reviewedDaysNote(event)} ${link('#about',t('coverageReport'))}</p>`;
 return `<p class="source-note">${esc(deferred?t(deferred.reason==='undated'?'undated':deferred.reason==='not_started_by_cutoff'?'notStarted':'notFinished'):t('pending'))}${deferred?.reason==='not_started_by_cutoff'&&db.meta.provenance.coverage.batch.as_of?` (${datefmt(db.meta.provenance.coverage.batch.as_of)})`:''}. ${link('#about',t('coverageReport'))}</p>`;
}
function historyCoverage(){
 if(!db.walkovers)return '';
 const el=state.lang==='el',reviews=Object.values(db.walkovers);
 const stored=Object.values(db.meta.season_coverage||{}).reduce((n,c)=>n+c.singles,0);
 const excluded=stored-totalSingles();
 const history=(db.historical?.fixtures||[]).reduce((n,f)=>n+f.results.length,0)+reviews.reduce((n,r)=>n+(r.results?.length||0),0);
 const refs=reviews.reduce((n,r)=>n+(r.references?.length||0),0);
 const items=[...(db.historical?[db.historical]:[]),...reviews].map(r=>{
  const e=getEvent(r.event_id);
  const count=r.references?1:r.results?.length||r.fixtures.reduce((n,f)=>n+f.results.length,0);
  return `<li>${esc(e.season)} · ${link('#event/'+encodeURIComponent(e.id),e.name)} · ${esc(t(r.references?'walkoverTab':'historyTab'))} (${count})</li>`;
 }).join('');
 const note=el?`Οι πίνακες κάλυψης μετρούν τις αρχικές εγγραφές. Από ${stored} αγώνες απλού, οι ${excluded} εξαιρούνται μετά τον έλεγχο των W.O. Στα στατιστικά προσμετρώνται ${totalSingles()}.`:`Coverage tables count imported records. Of ${stored} singles, ${excluded} are excluded after walkover review. Statistics include ${totalSingles()} singles.`;
 const text=el?`Τα ιστορικά αποτελέσματα (${history}) και οι παραπομπές σε πιθανές διπλές εγγραφές (${refs}) εμφανίζονται χωριστά στις διοργανώσεις.`:`Competition pages list ${history} historical results and ${refs} references to probable duplicates separately.`;
 return `<p data-history-coverage>${esc(note)}</p><details class="white-panel"><summary>${esc(t('historyTab'))}</summary><p>${esc(text)}</p><ul>${items}</ul></details>`;
}
function coverageDetails(){
 const coverage=db.meta.provenance?.coverage;if(!coverage)return '';
 const el=state.lang==='el',batch=coverage.batch;
 // Like the Competitions list, one season at a time, opening on the current one.
 const season=eventSeason(),filtered=db.events.filter(e=>(season==='all'||e.season===season)&&searchHit(e,state.query));
 const page=paginate(filtered);
 const deferred=new Map((batch?.deferred||[]).map(e=>['ttscore-'+e.event,e]));
 const summary=Object.entries(db.meta.season_coverage||{}).map(([season,c])=>{
  const events=db.events.filter(e=>e.season===season);
  return `<tr><td>${esc(season)}</td><td>${events.filter(e=>coverageRecord(e)).length}/${c.catalog_events}</td><td>${events.filter(e=>deferred.has(e.id)).length}</td><td>${c.events_with_results}</td><td>${c.singles}</td><td>${c.doubles}</td></tr>`;
 });
 const rows=page.rows.map(e=>{const c=coverageRecord(e),d=deferred.get(e.id);
  const status=c?`${c.scope==='available_results'?esc(t('availableThrough'))+' '+datefmt(c.snapshot_date):esc(t('checked'))} · ${c.issues||0} ${esc(t('sourceIssues'))}${c.categories_discovered?`<div>${c.categories_visited??c.categories_selected}/${c.categories_discovered} ${esc(t(c.categories_visited===undefined?'phaseCategories':'categoryViews'))}</div>`:''}`:esc(e.source_status==='legacy_not_in_current_catalog'?t('legacy'):d?t(d.reason==='undated'?'undated':d.reason==='not_started_by_cutoff'?'notStarted':'notFinished'):t('pending'));
  return `<tr><td>${link('#event/'+encodeURIComponent(e.id),e.name)}<div>${esc(e.season)} · ${esc((c?.phases||[]).map(p=>t(p)).join(', '))}</div></td><td>${c?.singles||0}</td><td>${c?.doubles||0}</td><td>${c?.fixtures||0}</td><td>${status}</td></tr>`;
 });
 return `<div class="white-panel" style="margin-top:24px"><h3>${esc(t('coverage'))}</h3>
 <p>${coverage.event_catalog.count||0} ${esc(t('events'))} · ${esc((coverage.event_catalog.seasons||[]).join(', '))}</p>
 ${batch?`<p>${batch.attempted}/${batch.eligible} ${batch.kind==='refresh'?esc(t('refreshChecked')):el?'πρόσθετες διοργανώσεις ελέγχθηκαν':'additional competitions checked'} · ${batch.pending} ${esc(t('pending'))} · ${batch.deferred.length} ${esc(t('deferred'))}. ${datefmt(batch.as_of)}</p>`:''}
 <p>${el?'Ο έλεγχος των δημόσιων σελίδων δεν αποδεικνύει πλήρες ιστορικό. Ορισμένες διοργανώσεις δεν έχουν αξιοποιήσιμα αποτελέσματα.':'Checking public pages does not establish complete history. Some competitions have no usable results.'}</p>
 <div class="link-row"><a class="text-link" href="coverage.json" download>${esc(t('coverageReport'))} (JSON)</a><a class="text-link" href="provenance.json" download>${esc(t('provenanceReport'))} (JSON)</a>${db.meta.ranking_history&&db.meta.partitions?`<a class="text-link" href="ranking-history-provenance.json" download>${esc(t('rankingHistoryReport'))} (JSON)</a>`:''}${db.meta.league_standings&&db.meta.partitions?`<a class="text-link" href="standings-provenance.json" download>${esc(t('standingsReport'))} (JSON)</a>`:''}</div>
 ${historyCoverage()}
 ${dataTable(['season','checked','deferred','withResults','results','doubles'],summary)}
 <p>${el?'Στιγμιότυπα κατάταξης':'Ranking snapshots'}: ${Object.entries((coverage.rankings||[]).reduce((m,r)=>{(m[r.category]=m[r.category]||[]).push(r);return m},{})).map(([c,rs])=>{const ds=rs.map(r=>r.date).sort();return `${esc(c)} · ${datefmt(ds[0])} – ${datefmt(ds[ds.length-1])} (${rs.length})`}).join('; ')}</p>
 <div class="filters"><label for="season-filter">${esc(t('season'))}</label><select id="season-filter" class="control">${seasons.map(v=>`<option value="${esc(v)}" ${v===season?'selected':''}>${esc(v)}</option>`).join('')}</select><label class="sr-only" for="search-events">${esc(t('search'))}</label><input id="search-events" type="search" class="control" value="${esc(state.query)}" placeholder="${esc(t('search'))}"></div>
 ${dataTable(['events','results','doubles','fixtures','status'],rows)}${page.controls}</div>`;
}
// How to report a mistake or ask for removal, and the reviewed identity corrections in this build.
function correctionsPanel(){
 const n=Object.keys(corrected.players||{}).length+Object.keys(corrected.clubs||{}).length;
 return `<div class="white-panel" style="margin-top:24px"><h3>${esc(t('corrections'))}</h3><p>${esc(t('correctionsText'))}</p><p class="source-note">${esc(t('correctionsPublic'))}</p>${n?`<p>${n} ${esc(t('identityFixes'))}.</p>`:''}<div class="link-row">${external(REPORT_URL,t('reportIssue'))}${n&&db.meta.partitions?`<a class="text-link" href="identity-corrections.json" download>${esc(t('identityReport'))} (JSON)</a>`:''}</div></div>`;
}
// Feedback form (#feedback). The site has no server, so the browser posts the message to
// Web3Forms, which forwards it by email. FEEDBACK_KEY is that service's access key; it is
// public by design (all it can do is send mail to its owner). While it is empty the form,
// the links to it and its route are absent.
const FEEDBACK_URL='https://api.web3forms.com/submit';
const FEEDBACK_KEY='e4632a59-f88d-4593-a338-f8254e0a719f';
const FEEDBACK_TOPICS=['idea','broken','unclear','other'];
const feedbackOn=()=>!!FEEDBACK_KEY;
// What the visitor has typed lives here, so a re-render (a language switch, a failed send) keeps it.
// `from` is the page they were on before opening the form; `trap` is a field people never see.
const fb={topic:'idea',message:'',email:'',trap:'',status:'idle',error:'',from:''};
function feedbackPage(){
 const el=state.lang==='el';
 const head=`<main class="container main">${crumb([['home',t('home')],['feedback',t('feedback')]])}<div class="paneltop"><div><span class="kicker">${esc(t('feedback'))}</span><h1 class="pagetitle">${esc(t('fbTitle'))}</h1><p>${esc(t('fbIntro'))}</p></div></div>`;
 if(fb.status==='sent')return head+`<div class="white-panel feedback-panel" role="status"><h3>${esc(t('fbThanks'))}</h3><p>${esc(t('fbThanksText'))}</p><div class="link-row"><button class="ghost-btn" id="fb-again" type="button">${esc(t('fbAgain'))}</button><a class="ghost-btn" href="${esc(fb.from||'#home')}">${esc(t('goBack'))}</a></div></div></main>`;
 const busy=fb.status==='sending';
 const page=fb.from?(el?`η σελίδα από την οποία ήρθατε (${fb.from}), `:`the page you came from (${fb.from}), `):'';
 const sentWith=el?`Μαζί με το μήνυμα στέλνονται ${page}η έκδοση του ιστότοπου και η γλώσσα. Το μήνυμα παραδίδεται με email μέσω της υπηρεσίας Web3Forms.`:`Sent with your message: ${page}the site version and the language. The message is delivered by email through the Web3Forms service.`;
 return head+`<form class="white-panel feedback-panel" id="feedback-form">`
  +`<div class="field"><label for="fb-topic">${esc(t('fbTopic'))}</label><select class="control" id="fb-topic">${FEEDBACK_TOPICS.map(k=>`<option value="${k}"${fb.topic===k?' selected':''}>${esc(t('fbTopic_'+k))}</option>`).join('')}</select></div>`
  +`<div class="field"><label for="fb-message">${esc(t('fbMessage'))}</label><textarea class="control" id="fb-message" rows="7" maxlength="4000" required>${esc(fb.message)}</textarea></div>`
  +`<div class="field"><label for="fb-email">${esc(t('fbEmail'))} <em>(${esc(t('fbOptional'))})</em></label><input class="control" type="email" id="fb-email" autocomplete="email" maxlength="200" value="${esc(fb.email)}" aria-describedby="fb-email-note"><small id="fb-email-note">${esc(t('fbEmailNote'))}</small></div>`
  +`<div hidden><label for="fb-website">Website</label><input id="fb-website" tabindex="-1" autocomplete="off" value="${esc(fb.trap)}"></div>`
  +(fb.error?`<p class="form-error" role="alert">${esc(t(fb.error))}</p>`:'')
  +`<button class="primary-btn" type="submit"${busy?' disabled':''}>${esc(t(busy?'fbSending':'fbSend'))}</button>`
  +`<p class="source-note">${esc(sentWith)}</p><p class="source-note">${esc(t('fbCorrections'))} ${external(REPORT_URL,t('reportIssue'))}</p></form></main>`;
}
function sendFeedback(){
 if(fb.status==='sending')return;
 const message=fb.message.trim(),email=fb.email.trim();
 fb.error=!message?'fbEmpty':email&&!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)?'fbBadEmail':'';
 if(fb.error){render();return;}
 // Only a script fills the hidden field: it gets the thanks and nothing is sent.
 if(fb.trap){fb.status='sent';fb.message='';render();return;}
 const body={access_key:FEEDBACK_KEY,subject:`${SITE_TITLE} feedback: ${dictionary.en['fbTopic_'+fb.topic]}`,from_name:SITE_TITLE,topic:dictionary.en['fbTopic_'+fb.topic],message,page:fb.from||'(opened directly)',version:db.meta.version||'',language:state.lang};
 if(email)body.email=email;
 fb.status='sending';render();
 Promise.resolve().then(()=>fetch(FEEDBACK_URL,{method:'POST',headers:{'Content-Type':'application/json',Accept:'application/json'},body:JSON.stringify(body)}))
  .then(response=>response.json().then(reply=>{if(!response.ok||!reply||reply.success!==true)throw new Error('Feedback was not accepted');}))
  .then(()=>{fb.status='sent';fb.message='';},()=>{fb.status='idle';fb.error='fbFailed';})
  .then(()=>{if(hashRoute().view==='feedback')render();});
}
// Where the form is offered from the About page.
function feedbackPanel(){return feedbackOn()?`<div class="white-panel" style="margin-top:24px"><h3>${esc(t('feedback'))}</h3><p>${esc(t('fbAbout'))}</p><div class="link-row">${link('#feedback',t('fbOpen')+' →')}</div></div>`:'';}
function aboutPage(){return `<main class="container main">${crumb([['home',t('home')],['about',t('about')]])}<div class="paneltop"><div><span class="kicker">${esc(t('openData'))}</span><h1 class="pagetitle">${esc(t('dataTransparency'))}</h1></div></div><div class="info-grid" style="margin-top:0"><div class="white-panel"><h3>${esc(t('sourcePolicy'))}</h3><p>${esc(t('dataTransparencyText'))}</p><p>${esc(t('statsNotComplete'))}</p><div class="link-row">${external('https://app.ttscore.io/customer/24',t('viewSource'))}</div></div><div class="white-panel"><h3>${esc(t('importStatus'))}</h3><div class="progress"><span>${db.events.length} ${esc(t('events'))}</span><span>${db.players.length} ${esc(t('players'))}</span><span>${totalSingles()} ${esc(t('results'))}</span><span>${totalDoubles()} ${esc(t('doubles'))}</span><span>${db.meta.table_counts?.rankings??db.rankings.length} ${esc(t('rankings'))}</span></div><p style="margin-top:20px">${esc(t('coverage'))} · ${esc((db.meta.dataset_sha256||'').slice(0,16))}</p>${freshness()}</div><div class="white-panel"><h3>${esc(t('architecture'))}</h3><p>${esc(t('architectureText'))}</p><p>${esc(t('openData'))}</p></div><div class="white-panel"><h3>${esc(t('importPlan'))}</h3><p>${esc(t('importPlanText'))}</p><p class="source-note">CSV → Python validation → static HTML → GitHub Pages.</p></div></div>${correctionsPanel()}${feedbackPanel()}${privacyPanel()}${coverageDetails()}${db.meta.partitions?`<p class="source-note"><a class="text-link" href="offline.html" download>${state.lang==='el'?'Λήψη πλήρους αρχείου για χρήση χωρίς σύνδεση':'Download complete archive for offline use'} (HTML)</a></p>`:''}</main>`;}
// Visit counter. GitHub Pages reports no visitor numbers, so the hosted page tells GoatCounter
// once per load that the site was opened. VISITS_CODE is the GoatCounter site code (the
// subdomain of its dashboard; public by design). While it is empty nothing is sent and the
// privacy notice says the site keeps no visit statistics. The request names the fixed path
// "/" and never the route, so the counter cannot tell which profile was opened; of a
// referring page on another site only the address without query or fragment is passed on.
// Nothing is sent from the offline copy, from any host but VISITS_HOST (previews, forks) or
// from a browser that asks not to be tracked (Do Not Track, Global Privacy Control).
const VISITS_CODE='thanospol';
const VISITS_HOST='thanospolimeridis.github.io';
const VISITS_PRIVACY_URL='https://www.goatcounter.com/help/privacy';
const visitsOn=()=>/^[a-z0-9][a-z0-9-]*$/i.test(VISITS_CODE)&&!!db.meta.partitions;
// Whether this copy, in this browser, may contact GoatCounter at all.
function visitsHere(){
 if(!visitsOn()||location.hostname!==VISITS_HOST)return false;
 const browser=typeof navigator==='object'&&navigator||{};
 return browser.doNotTrack!=='1'&&browser.globalPrivacyControl!==true;
}
function countVisit(){
 if(!visitsHere()||typeof Image!=='function')return;
 let from='';
 try{const page=new URL(document.referrer);if(/^https?:$/.test(page.protocol)&&page.hostname!==location.hostname)from=page.origin+page.pathname;}catch{/* No referring page. */}
 new Image().src=`https://${VISITS_CODE}.goatcounter.com/count?p=/${from?'&r='+encodeURIComponent(from):''}&rnd=${Math.random().toString(36).slice(2,8)}`;
}
// Visit count in the footer. VISITS_SINCE is the day counting began; while it is set, a page
// that may contact GoatCounter also reads the number of visits counted so far and the footer
// shows it. GoatCounter serves that number only while "Allow adding visitor counts on your
// website" is on in its settings, and up to four hours late. Whenever the number cannot be
// read the footer shows no count. An empty VISITS_SINCE switches this off.
const VISITS_SINCE='2026-12-05';
const visitsShown=()=>visitsOn()&&/^\d{4}-\d\d-\d\d$/.test(VISITS_SINCE);
let visitTotal=0;
async function loadVisitTotal(){
 if(!visitsShown()||!visitsHere()||typeof fetch!=='function')return;
 try{
  const response=await fetch(`https://${VISITS_CODE}.goatcounter.com/counter/${encodeURIComponent('/')}.json`);
  if(!response.ok)return;
  // The count arrives as text with thousands separators, such as "12 345".
  const digits=String((await response.json()).count).replace(/[\s.,'’]/g,'');
  if(!/^[1-9]\d{0,14}$/.test(digits))return;
  visitTotal=Number(digits);
  // Written into the footer in place: a number that arrives late must not redraw the page
  // under the visitor. Every later render draws it with the footer.
  const slot=document.getElementById('visit-total');
  if(slot)slot.innerHTML=visitsTag();
 }catch{/* Without the number the footer shows no count. */}
}
function visitsTag(){
 if(!visitTotal)return '';
 const el=state.lang==='el',n=new Intl.NumberFormat(el?'el-GR':'en-US').format(visitTotal);
 // Kept on one line, so a narrow footer wraps before the count and not inside its date.
 return ` · <span class="footer-visits">${n} ${el?(visitTotal===1?'επίσκεψη':'επισκέψεις')+' από':(visitTotal===1?'visit':'visits')+' since'} ${datefmt(VISITS_SINCE)}</span>`;
}
// Privacy notice for the people named in the archive (GDPR Article 14) and for visitors.
// PRIVACY_CONTACT is the published controller identity: fill in `operator` (who runs the site)
// and `email` (a private route for requests). While `email` is empty, requests go to the
// public issue form, and the notice says that they are public.
const PRIVACY_CONTACT={operator:'',email:'',requestUrl:REPORT_URL};
const FEEDBACK_PRIVACY_URL='https://web3forms.com/privacy';
function privacyPanel(){
 const el=state.lang==='el',{operator,email,requestUrl}=PRIVACY_CONTACT;
 const mail=/^[^\s@<>"]+@[^\s@<>"]+\.[^\s@<>"]+$/.test(email)?`<a class="text-link" href="mailto:${esc(email)}">${esc(email)}</a>`:'';
 const item=(title,text)=>`<p><strong>${esc(title)}</strong> ${text}</p>`;
 const who=el
  ?`Το Greek TT Archive είναι ανεξάρτητο έργο ανοιχτού κώδικα, χωρίς διαφημίσεις ή συνδρομές. Δεν το διαχειρίζεται η ΕΦΟΕπΑ ούτε το TTScore.${operator?` Υπεύθυνος επεξεργασίας: ${esc(operator)}.`:''}`
  :`Greek TT Archive is an independent open-source project with no advertising or subscriptions. It is not run by the Hellenic Table Tennis Federation (HTTF) or by TTScore.${operator?` Data controller: ${esc(operator)}.`:''}`;
 const contact=mail
  ?(el?`Γράψτε στο ${mail} με το ονοματεπώνυμο ή τον αριθμό μητρώου (ΑΜ) του προφίλ.`:`Write to ${mail} with the name or registration number (Reg.) shown on the profile.`)
  :(el?'Στείλτε αίτημα από τον παρακάτω σύνδεσμο, με το ονοματεπώνυμο ή τον αριθμό μητρώου (ΑΜ) του προφίλ. Τα αιτήματα στο GitHub είναι δημόσια: μη γράφετε περισσότερα προσωπικά στοιχεία από όσα χρειάζονται.':'Send a request from the link below, with the name or registration number (Reg.) shown on the profile. Requests on GitHub are public: include no more personal detail than needed.');
 const hosting=db.meta.partitions?(el?' Φιλοξενείται στο GitHub Pages, που καταγράφει τεχνικά στοιχεία σύνδεσης όπως τη διεύθυνση IP.':' It is hosted on GitHub Pages, which logs technical connection details such as your IP address.'):'';
 // What the feedback form sends and where it goes; shown only while the form is switched on.
 // Retention, transfers and spam filtering are as Web3Forms' privacy policy states them (13 Jul 2026).
 const feedback=!feedbackOn()?'':el
  ?item('Φόρμα σχολίων.','Η χρήση της φόρμας είναι προαιρετική. Στέλνει το θέμα και το μήνυμά σας, το email σας αν το δώσετε, τη σελίδα από την οποία ήρθατε, την έκδοση του ιστότοπου και τη γλώσσα. Ο browser σας τα στέλνει στην υπηρεσία Web3Forms, που τα προωθεί με email στα εισερχόμενα του διαχειριστή του ιστότοπου. Η Web3Forms λαμβάνει επίσης τη διεύθυνση IP σας. Σύμφωνα με την πολιτική απορρήτου της, μπορεί να διαβιβάσει την IP και το email σε φίλτρα ανεπιθύμητων μηνυμάτων, λειτουργεί από την Ινδία (οι διαβιβάσεις από την ΕΕ βασίζονται σε τυποποιημένες συμβατικές ρήτρες) και διατηρεί τις υποβολές έως τρία χρόνια.')
  :item('Feedback form.','Using the form is optional. It sends your topic and message, your email address if you give one, the page you came from, the site version and the language. Your browser sends these to Web3Forms, a form-to-email service, which forwards them by email to the site owner\'s inbox. Web3Forms also receives your IP address. Its privacy policy says that it may pass the IP and email address to spam filters, that it operates from India (transfers from the EU rely on Standard Contractual Clauses) and that it keeps submissions for up to three years.');
 // What the visit counter sends and what GoatCounter keeps; shown only while the counter is switched on.
 // What GoatCounter stores and where is as its privacy policy states it (8 June 2025). "Totals" holds
 // while its setting to collect individual page views stays off, which is how an account starts.
 const visits=!visitsOn()?'':el
  ?item('Μέτρηση επισκέψεων.','Για να φαίνεται πόσο χρησιμοποιείται το αρχείο, η σελίδα ειδοποιεί την υπηρεσία στατιστικών επισκεψιμότητας GoatCounter μία φορά σε κάθε άνοιγμά της. Το αίτημα δηλώνει μόνο ότι ο ιστότοπος ανοίχτηκε και, αν ήρθατε από σύνδεσμο σε άλλον ιστότοπο, τη διεύθυνση εκείνης της σελίδας· δεν δηλώνει ποια διοργάνωση, ποιον αθλητή ή ποιο σωματείο βλέπετε. Η GoatCounter δεν χρησιμοποιεί cookies και δεν αποθηκεύει τίποτα στον browser σας. Μαζί με το αίτημα λαμβάνει τη διεύθυνση IP σας και στοιχεία του browser σας, και από αυτά καταγράφει μια τοποθεσία (όπως τη χώρα), τον browser, το λειτουργικό σύστημα και τη γλώσσα. Σύμφωνα με την πολιτική απορρήτου της, η διεύθυνση IP δεν γράφεται ποτέ σε δίσκο: κρατείται στη μνήμη έως οκτώ ώρες, ώστε η ίδια επίσκεψη να μη μετριέται δύο φορές. Τα στοιχεία τηρούνται ως σύνολα, σε διακομιστές στη Φινλανδία και τη Γερμανία.'+(visitsShown()?' Η σελίδα διαβάζει επίσης από την GoatCounter τον αριθμό των επισκέψεων που έχουν μετρηθεί, για να τον δείχνει στο κάτω μέρος της· με το αίτημα αυτό η GoatCounter λαμβάνει ξανά τη διεύθυνση IP σας και στοιχεία του browser σας.':'')+' Νομική βάση είναι το έννομο συμφέρον να είναι γνωστό πόσο χρησιμοποιείται το αρχείο (άρθρο 6 παρ. 1 στοιχ. στ΄ ΓΚΠΔ). Δεν στέλνεται τίποτα αν ο browser σας ζητά να μην παρακολουθείται (Do Not Track ή Global Privacy Control).')
  :item('Visit counting.','To show how much the archive is used, the page notifies GoatCounter, a visitor-statistics service, once each time it is opened. The request says only that the site was opened and, if you followed a link from another site, the address of that page; it does not say which competition, athlete or club you look at. GoatCounter sets no cookies and stores nothing in your browser. With the request it receives your IP address and your browser\'s details, and from them it records a location (such as the country), the browser, the operating system and the language. Its privacy policy says that the IP address is never written to disk: it is held in memory for up to eight hours so that the same visit is not counted twice. The figures are kept as totals, on servers in Finland and Germany.'+(visitsShown()?' The page also reads from GoatCounter the number of visits counted so far, to show it at the foot of the page; with that request GoatCounter again receives your IP address and your browser\'s details.':'')+' The legal basis is the legitimate interest in knowing how much the archive is used (GDPR Article 6(1)(f)). Nothing is sent if your browser asks not to be tracked (Do Not Track or Global Privacy Control).');
 return `<div class="white-panel" style="margin-top:24px"><h3>${el?'Προσωπικά δεδομένα':'Privacy and personal data'}</h3><p>${who}</p>${el
  ?item('Τι δημοσιεύεται.','Ονοματεπώνυμο, αριθμός μητρώου ομοσπονδίας, σωματείο, αγωνιστική και ηλικιακή κατηγορία, αποτελέσματα αγώνων και θέσεις στην επίσημη κατάταξη. Τα στοιχεία προέρχονται από τις δημόσιες σελίδες της ΕΦΟΕπΑ στο TTScore· δεν συλλέγονται από τους ίδιους τους αθλητές.')
   +item('Τι δεν δημοσιεύεται.','Ημερομηνία ή έτος γέννησης, εθνικότητα, στοιχεία επικοινωνίας και σημειώσεις μητρώου.')
   +item('Σκοπός και νομική βάση.','Η τήρηση ενός αναζητήσιμου αρχείου της ελληνικής αγωνιστικής επιτραπέζιας αντισφαίρισης: αποτελέσματα, στατιστικά και ιστορικό κατάταξης. Νομική βάση είναι το έννομο συμφέρον για την τεκμηρίωση δημόσιων αγωνιστικών αποτελεσμάτων (άρθρο 6 παρ. 1 στοιχ. στ΄ ΓΚΠΔ). Τα στοιχεία παραμένουν όσο δημοσιεύεται το αρχείο ή μέχρι να ζητηθεί η αφαίρεσή τους.')
   +item('Τα δικαιώματά σας.','Μπορείτε να ζητήσετε αντίγραφο, διόρθωση ή αφαίρεση των στοιχείων που σας αφορούν, ή να αντιταχθείτε στη δημοσίευσή τους. Για ανήλικους αθλητές το αίτημα μπορεί να το υποβάλει γονέας ή κηδεμόνας. Τα αιτήματα αφαίρεσης γίνονται σεβαστά και απαντώνται εντός ενός μηνός. Έχετε επίσης δικαίωμα καταγγελίας στην Αρχή Προστασίας Δεδομένων Προσωπικού Χαρακτήρα.')
   +item('Επικοινωνία.',contact)
   +item('Επισκέπτες.',`Ο ιστότοπος δεν χρησιμοποιεί cookies${visits?'':', στατιστικά επισκεψιμότητας'} ή διαφημίσεις· αποθηκεύει στον browser σας μόνο την επιλογή γλώσσας, την επιλογή φωτεινής ή σκοτεινής εμφάνισης, αν κάνετε μία, και τους αθλητές και τα σωματεία που επιλέγετε να ακολουθείτε. Η λίστα αυτή μένει εκεί: δεν αποστέλλεται πουθενά και ο ιστότοπος δεν ζητά τίποτα εξαιτίας της.${hosting}`)
  :item('What is published.','Name, federation registration number, club, competition and age category, match results and official ranking positions. The records come from the HTTF public pages on TTScore; they are not collected from the athletes themselves.')
   +item('What is not published.','Date or year of birth, nationality, contact details and registration notes.')
   +item('Purpose and legal basis.','To keep a searchable record of competitive table tennis in Greece: results, statistics and ranking history. The legal basis is the legitimate interest in documenting public sporting results (GDPR Article 6(1)(f)). Records stay for as long as the archive is published, or until their removal is requested.')
   +item('Your rights.','You can ask for a copy, a correction or the removal of records about you, or object to their publication. For an athlete who is a minor, a parent or guardian can make the request. Removal requests are honoured and answered within one month. You also have the right to complain to the Hellenic Data Protection Authority.')
   +item('Contact.',contact)
   +item('Visitors.',`The site uses no cookies${visits?'':', analytics'} or advertising; it stores only your language choice, your choice of light or dark appearance if you make one, and the athletes and clubs you choose to follow in your browser. That list stays there: it is sent nowhere, and the site requests nothing because of it.${hosting}`)
  }${visits}${feedback}<div class="link-row">${mail?'':external(requestUrl,el?'Αίτημα διόρθωσης ή αφαίρεσης':'Request a correction or removal')}${external('https://www.dpa.gr/',el?'Αρχή Προστασίας Δεδομένων':'Hellenic Data Protection Authority')}${visits?external(VISITS_PRIVACY_URL,el?'Πολιτική απορρήτου GoatCounter':'GoatCounter privacy policy'):''}${feedback?external(FEEDBACK_PRIVACY_URL,el?'Πολιτική απορρήτου Web3Forms':'Web3Forms privacy policy'):''}</div></div>`;
}
// An address with no page behind it: a mistyped or old link, or a record the archive no longer holds.
// It says so, and not that results are awaited, which is what the empty state of a list says.
function notFound(){return `<main class="container main">${crumb([['home',t('home')],['home','404']])}<div class="empty"><div class="empty-icon" aria-hidden="true">◌</div><h1 class="empty-title">${esc(t('pageMissing'))}</h1><p>${esc(t('pageMissingText'))}</p></div><a href="#home" class="text-link">${esc(t('goBack'))}</a></main>`;}
const EVENT_KINDS=['individual','team_league','team_cup','unchecked'],TEAM_KINDS=['team_league','team_cup'];
const kindCache=new Map();
// Type comes from the source navigation recorded at import, never from event names.
// Order matters: team cups and play-offs also expose knockout views.
function eventKind(e){
 if(!e||!e.id)return 'unchecked';
 if(kindCache.has(e.id))return kindCache.get(e.id);
 const c=db.meta.provenance?.coverage||{},id=e.id.replace(/^ttscore-/,''),phases=c.events?.[id]?.phases||[];
 // An individual round robin can also appear in TTScore's league view.
 const kind=c.reviewed_individual_leagues?.[id]?'individual'
  :c.team_tournaments?.[id]?'team_cup'
  :phases.includes('league')||c.leagues?.[id]||e.type==='league'?'team_league'
  :phases.some(p=>['groups','knockout','consolation'].includes(p))||e.type==='open'?'individual'
  :e.type==='cup'?'team_cup':'unchecked';
 kindCache.set(e.id,kind);return kind;
}
const kindTag=e=>{const k=eventKind(e);return `<span class="tag kind-${k}">${esc(t('kind_'+k))}</span>`;};
const kindIcon={individual:'●',team_league:'▦',team_cup:'◆',unchecked:'○'};
const initials=name=>String(name||'?').split(/[\s/.-]+/).filter(Boolean).slice(0,2).map(w=>w.charAt(0)).join('').toUpperCase()||'?';
const regNo=id=>/^httf-\d+$/.test(id||'')?`${t('regNo')} ${id.slice(5)}`:'';
function eventPlayers(id){const counts=db.meta.event_player_counts;if(counts)return counts[id]||0;return new Set((matchesByEvent.get(id)||[]).filter(m=>m.status==='completed').flatMap(m=>[m.player1_id,m.player2_id])).size;}
// Hosted list pages load no result files, so they read build-time totals.
function playerTotals(id){const s=db.meta.player_summary;if(s){const v=s[id]||[0,0];return {played:v[0],won:v[1]};}const ms=completedForPlayer(id);return {played:ms.length,won:ms.filter(m=>m.winner_id===id).length};}
let rankIndexCache=null;
function rankingIndex(){
 if(rankIndexCache)return rankIndexCache;
 const latestDate=new Map();for(const r of db.rankings){const d=latestDate.get(r.category);if(!d||d<r.date)latestDate.set(r.category,r.date);}
 const byPlayer=new Map();for(const r of db.rankings){if(r.date!==latestDate.get(r.category))continue;if(!byPlayer.has(r.player_id))byPlayer.set(r.player_id,[]);byPlayer.get(r.player_id).push(r);}
 for(const [id,list] of byPlayer)byPlayer.set(id,seniorFirst(list));
 return rankIndexCache={latestDate,byPlayer,cats:sortCategories(latestDate.keys())};
}
// The club an athlete is shown with, and the date of the ranking list that names it. The label kept
// with the athlete (club_id, club_as_of) was read from a list once and does not follow later lists,
// so it gives way to the athlete's rows on each category's newest list when those name one club the
// archive knows: the rule of the journey panel's "newest ranking list" line. Club and date always
// come from the same place. Where the newest lists name no known club, or more than one, the kept
// label stands with its own date. An athlete the archive holds without a club is given none here.
// It reads only the lists the page already holds, so it never causes a request.
function listedClub(p){
 const kept={id:p.club_id||'',date:p.club_as_of||''};
 if(!kept.id)return kept;
 const rows=(rankingIndex().byPlayer.get(p.id)||[]).filter(r=>clubById.has(r.club_id));
 return new Set(rows.map(r=>r.club_id)).size===1?{id:rows[0].club_id,date:rows.reduce((d,r)=>r.date>d?r.date:d,'')}:kept;
}
function sectionSwitch(active){return `<div class="seg" role="navigation">${['players','clubs'].map(k=>`<a class="seg-btn ${active===k?'active':''}" href="#${k}" ${active===k?'aria-current="page"':''}>${esc(t(k))}</a>`).join('')}</div>`;}
// The source's venue field often carries the registration deadline as well ("… ΛΗΞΗ ΔΗΛΩΣΕΩΝ 4/3",
// "… ΔΗΛΩΣΕΙΣ ΣΥΜΜΕΤΟΧΗΣ Από … ώρα 23.59", "… ΛΗΞΗ ΔΗΛ. 20.11"). The page splits it there for display only: the venue is
// shown wherever the competition is, the note only while it has not started. The stored field is
// left exactly as the source wrote it, and search still reads all of it.
const REGISTRATION=/(?:(?:Λ[ΗΉ]Ξ[ΗΉ]|ΣΥΜΠΛΗΡ[ΩΏ]ΜΑΤΙΚ[ΕΈ]Σ)\s+)?Δ[ΗΉ]Λ[ΩΏ]Σ?[ΕΈ](?:[ΙΊ]Σ|[ΩΏ]Ν)|Λ[ΗΉ]Ξ[ΗΉ]\s+Δ[ΗΉ]Λ\./iu;
function venueParts(region){
 const text=String(region||'').trim(),at=text.search(REGISTRATION);
 if(at<0)return {venue:text,note:''};
 let venue=text.slice(0,at).replace(/[\s\-–—(,:;/]+$/u,'');
 // A full stop left at the end goes, unless it closes an abbreviation such as "Κ.Γ.".
 const last=venue.split(/\s+/).pop()||'';if(/^[^.]+\.$/u.test(last))venue=venue.slice(0,-1);
 let note=text.slice(at).trim();if(note.endsWith(')')&&!note.includes('('))note=note.slice(0,-1).trim();
 return {venue,note};
}
// Competitions that share a name within a season (the regional rounds of one championship, mostly)
// are told apart in lists by where they are held: that is shown beside the name, not under it.
// Only a venue that no other competition of the same name has is shown, and the pairs are worked
// out once over the whole archive, so a search or a filter never changes how a row is named.
let whereCache=null;
function eventWhere(e){
 if(!whereCache){
  whereCache=new Map();const groups=new Map();
  for(const x of db.events){const key=String(x.season||'')+'\u0000'+String(x.name||'');if(!groups.has(key))groups.set(key,[]);groups.get(key).push(x);}
  for(const group of groups.values()){
   if(group.length<2)continue;
   const venues=group.map(x=>venueParts(x.region).venue);
   group.forEach((x,i)=>{if(venues[i]&&venues.indexOf(venues[i])===venues.lastIndexOf(venues[i]))whereCache.set(x.id,venues[i]);});
  }
 }
 return whereCache.get(e.id)||'';
}
function eventRow(e){
 const n=completedByEvent.get(e.id)||0,k=eventKind(e),planned=isPlanned(e),where=eventWhere(e),venue=venueParts(e.region).venue;
 // The dates place a competition in its season; the season is shown only when no date is known.
 const dates=e.start_date&&e.end_date&&e.start_date!==e.end_date?`${datefmt(e.start_date)} – ${datefmt(e.end_date)}`:e.start_date||e.end_date?datefmt(e.start_date||e.end_date):esc(e.season||'—');
 return `<a class="event-row" href="#event/${encodeURIComponent(e.id)}">${planned?'<div class="event-badge is-planned" aria-hidden="true">◷</div>':`<div class="event-badge kind-${k}" aria-hidden="true">${kindIcon[k]}</div>`}<div class="event-row-main"><h3>${eventName(e)}${where?` <span class="event-where">· ${esc(where)}</span>`:''}</h3><div class="event-row-meta">${planned?plannedTag(e):kindTag(e)}<span>${dates}</span>${venue&&!where?`<span class="ellipsis">${esc(venue)}</span>`:''}</div></div><div class="event-row-stats">${n?`<span><b>${n}</b> ${esc(t('matchesShort'))}</span><span><b>${eventPlayers(e.id)}</b> ${esc(t('playersShort'))}</span>`:`<span class="smallmuted">${esc(t(planned?'noResultsYetShort':k==='unchecked'?'pending':'noResultsYet'))}</span>`}</div><span class="event-row-go" aria-hidden="true">›</span></a>`;
}
// Won–lost with a proportion bar. The label says the same in words for screen readers.
function winLoss(played,won){
 if(!played)return `<div class="wl"><span class="smalltext">${esc(t('noMatchesImported'))}</span></div>`;
 const lost=played-won;
 return `<div class="wl" role="img" aria-label="${played} ${esc(t('matchesShort'))}: ${won} ${esc(lower(t('wins')))}, ${lost} ${esc(lower(t('losses')))}"><span class="wl-rec"><b class="won">${won}</b><i>–</i><b class="lost">${lost}</b></span><span class="wl-bar"><i style="width:${Math.round(100*won/played)}%"></i></span></div>`;
}
function identityLabel(id){
 const event=/^ttscore-local-(\d+)-/.exec(id||'')?.[1];
 if(event&&db.meta.provenance?.coverage?.reviewed_individual_leagues?.[event]?.players?.includes(id)){
  return (state.lang==='el'?'Μόνο στη διοργάνωση #':'Event only #')+event;
 }
 return regNo(id);
}
const clubLine=(club,id)=>[club?getClub(club).name:'',identityLabel(id)].filter(Boolean).join(' · ');
function eventSummary(ms){
 const rows=new Map();
 for(const m of ms){if(m.status!=='completed')continue;
  // Club comes from the match sheet: a profile's club label is read from a ranking list and dates nothing.
  for(const [pid,club] of [[m.player1_id,m.club1_id],[m.player2_id,m.club2_id]]){const r=rows.get(pid)||{id:pid,club:'',played:0,won:0};r.played++;if(m.winner_id===pid)r.won++;if(club)r.club=club;rows.set(pid,r);}}
 return [...rows.values()].sort((a,b)=>b.won-a.won||(a.played-a.won)-(b.played-b.won)||getPlayer(a.id).name.localeCompare(getPlayer(b.id).name,'el'));
}
function eventPlayerRow(r){const p=getPlayer(r.id);return `<div class="player-row"><div class="avatar" aria-hidden="true">${esc(initials(p.name))}</div><div class="player-row-main">${link('#player/'+encodeURIComponent(r.id),p.name,'listname')}<div class="listmeta">${esc(clubLine(r.club,r.id))}</div></div>${winLoss(r.played,r.won)}<button type="button" class="text-link" data-event-player="${esc(r.id)}">${esc(t('showMatches'))} →</button></div>`;}
// A two-line scoreboard: one line per player, the winner first, each game in its own column.
function matchEntry(m){
 const done=m.status==='completed',flip=done&&m.winner_id===m.player2_id;
 const [a,b]=flip?[m.player2_id,m.player1_id]:[m.player1_id,m.player2_id],[ca,cb]=flip?[m.club2_id,m.club1_id]:[m.club1_id,m.club2_id];
 const sa=flip?m.score2:m.score1,sb=flip?m.score1:m.score2;
 const has=v=>v!==null&&v!==undefined&&v!=='';
 const games=(m.games||[]).map(g=>flip?[g[1],g[0]]:g);
 const line=(pid,club,sets,i,win)=>`<div class="mr-line ${win?'win':''}"><span class="mr-mark">${win?`<span aria-hidden="true">✓</span><span class="sr-only">${esc(t('winner'))}</span>`:''}</span><span class="mr-player">${link('#player/'+encodeURIComponent(pid),getPlayer(pid).name,'listname')}${club?`<span class="listmeta">${esc(getClub(club).name)}</span>`:''}</span><span class="mr-sets">${has(sets)?esc(sets):'—'}</span><span class="mr-games">${games.map(g=>Number(g[i])>Number(g[1-i])?`<b>${esc(g[i])}</b>`:`<span>${esc(g[i])}</span>`).join('')}</span></div>`;
 return `<article class="match-row" aria-label="${esc(getPlayer(a).name)} – ${esc(getPlayer(b).name)}${has(sa)&&has(sb)?` ${esc(sa)}–${esc(sb)}`:''}"><div class="mr-meta"><span class="mr-date">${playday(m.date,m.event_id)}</span><span>${esc(t(m.phase||'league'))}${m.category?' · '+esc(m.category):''}</span>${done?'':`<span class="mr-status">${esc(t(m.status))}</span>`}</div><div class="mr-board">${line(a,ca,sa,0,done&&m.winner_id===a)}${line(b,cb,sb,1,false)}</div><div class="mr-src">${singlesSource(m)}</div></article>`;
}
// The list the Athletes page shows: a chosen tab, else the first senior list (men); a
// search before any tab is chosen covers every athlete.
function rosterCategory(){return state.rosterCat||(state.query.trim()?'all':rankingIndex().cats[0]||'all');}
// Every published snapshot date of a category, newest first.
function snapshotDates(cat){
 const hosted=db.meta.ranking_dates;
 return hosted?[...(hosted[cat]||[])].sort().reverse():[...new Set(db.rankings.filter(r=>r.category===cat).map(r=>r.date))].sort().reverse();
}
// A month as it stands alone ("Οκτώβριος", "October"): the form a month takes next to a year.
function monthName(date){
 const part=new Intl.DateTimeFormat(state.lang==='el'?'el-GR':'en-GB',{month:'long',year:'numeric',timeZone:'UTC'}).formatToParts(new Date(date+'T12:00:00Z')).find(x=>x.type==='month');
 return part?part.value:date.slice(5,7);
}
// Year and month of the snapshot to list. Two snapshots in one month also show their day.
function snapshotPicker(dates,shown,latest){
 const year=shown.slice(0,4),years=[...new Set(dates.map(d=>d.slice(0,4)))];
 const perMonth=new Map();for(const d of dates)perMonth.set(d.slice(0,7),(perMonth.get(d.slice(0,7))||0)+1);
 const months=dates.filter(d=>d.startsWith(year)).map(d=>`<option value="${d}" ${d===shown?'selected':''}>${esc(monthName(d))}${perMonth.get(d.slice(0,7))>1?' · '+Number(d.slice(8)):''}</option>`).join('');
 return `<span class="snap-pick"><label class="sr-only" for="roster-year">${esc(t('snapYear'))}</label><select id="roster-year" class="control">${years.map(y=>`<option value="${y}" ${y===year?'selected':''}>${y}</option>`).join('')}</select><label class="sr-only" for="roster-month">${esc(t('snapMonth'))}</label><select id="roster-month" class="control">${months}</select>${shown!==latest?`<button type="button" id="roster-latest" class="ghost-btn small">${esc(t('snapLatest'))}</button>`:''}</span>`;
}
// The Athletes list shows ROSTER_STEP rows at first; "Load more" adds the next step and
// "Show all" the rest, both in place, so the rows already listed and the scroll stay put.
const ROSTER_STEP=200;
let rosterView=null,rosterScroll=null;
const rosterNum=n=>Number(n).toLocaleString(state.lang==='el'?'el-GR':'en-US');
const rosterCount=(shown,total)=>`1–${rosterNum(shown)} / ${rosterNum(total)}`;
function rosterGrow(all){
 const v=rosterView;if(!v)return;
 const from=Math.min(v.rows.length,Math.max(ROSTER_STEP,state.rosterShown)),to=all?v.rows.length:Math.min(v.rows.length,from+ROSTER_STEP);
 state.rosterShown=to;
 const list=typeof document.querySelector==='function'?document.querySelector('.player-list.is-roster'):null;
 if(!list){render();rosterSave();return;}
 const last=list.lastElementChild;
 list.insertAdjacentHTML('beforeend',v.rows.slice(from,to).map(v.row).join(''));
 const counter=document.getElementById('roster-count');if(counter)counter.textContent=rosterCount(to,v.rows.length);
 if(to>=v.rows.length){const bar=document.getElementById('roster-more-bar');if(bar)bar.remove();}
 // When the buttons go, keyboard focus carries on from the first row added.
 const first=last&&last.nextElementSibling;if(first&&to>=v.rows.length)first.focus({preventScroll:true});
 rosterSave();
}
// Remember in this history entry what the Athletes page lists and how far down it is,
// so Back from a profile returns to the same place. A new visit to the page starts fresh.
function rosterSave(){
 if(typeof history==='undefined'||!history.replaceState||hashRoute().view!=='players')return;
 try{history.replaceState({roster:{cat:state.rosterCat,date:state.rosterDate,sort:state.rosterSort,query:state.query,shown:state.rosterShown,y:window.scrollY||0}},'',location.href)}catch{}
}
// Every other page does the same with its own filters and its scroll: followed from a link and
// come back to with Back, a list is as it was left, on the season, page and row it was on.
// A page opened any other way starts fresh, at the top.
const PLACE_KEYS=['profileAll','page','phaseFilter','query','season','type','withResults','eventTab','eventPlayer','eventCategory','profileKind','clubSeason','chartRange','chartCat','h2hQuery1','h2hQuery2','rankCategory','rankDate'];
let placeScroll=null;
function placeSave(){
 if(typeof history==='undefined'||!history.replaceState)return;
 if(hashRoute().view==='players'){rosterSave();return;}
 try{history.replaceState({place:{hash:location.hash,y:window.scrollY||0,s:Object.fromEntries(PLACE_KEYS.map(k=>[k,state[k]]))}},'',location.href)}catch{}
}
function playersPage(){
 const idx=rankingIndex(),cat=rosterCategory();
 const sort=['rank','played','name'].includes(state.rosterSort)?state.rosterSort:'rank';
 // A chosen list holds one snapshot: the latest, or a past one from its own file.
 const latest=cat==='all'?'':idx.latestDate.get(cat)||'',dates=cat==='all'?[]:snapshotDates(cat);
 const shown=state.rosterDate&&dates.includes(state.rosterDate)?state.rosterDate:latest,past=shown!==latest;
 const snapshot=new Map();
 if(cat!=='all'){const pool=past&&db.meta.partitions?db.rankingRows||[]:db.rankings;for(const r of pool)if(r.category===cat&&r.date===shown)snapshot.set(r.player_id,r);}
 // The position a row shows: in the chosen list, or for all athletes in the most senior list they hold.
 const rankIn=p=>cat==='all'?(idx.byPlayer.get(p.id)||[])[0]:snapshot.get(p.id);
 // A chosen list is read from its own rows, so an athlete listed then is never missed.
 let rows=(cat==='all'?db.players:[...snapshot.keys()].map(getPlayer)).filter(p=>searchHit(p,state.query));
 const totals=new Map(rows.map(p=>[p.id,playerTotals(p.id)]));
 const byName=(a,b)=>a.name.localeCompare(b.name,'el');
 const byPlayed=(a,b)=>totals.get(b.id).played-totals.get(a.id).played||byName(a,b);
 // By official position; at the same position the senior lists go in their usual order (men, women).
 // Athletes with no official ranking follow, the ones with more imported matches first.
 const byRank=(a,b)=>{const x=rankIn(a),y=rankIn(b);return (x?0:1)-(y?0:1)||(x&&y?x.rank-y.rank||byCategory(x.category,y.category)||byName(a,b):byPlayed(a,b));};
 rows.sort(sort==='rank'?byRank:sort==='played'?byPlayed:byName);
 // The list grows in steps of ROSTER_STEP and starts over when what it lists changes.
 const key=[cat,shown,sort,state.query].join('|');
 // A list restored by Back (rosterKey null) keeps the length it had.
 if(key!==state.rosterKey){if(state.rosterKey!==null)state.rosterShown=ROSTER_STEP;state.rosterKey=key;}
 const count=Math.min(rows.length,Math.max(ROSTER_STEP,state.rosterShown));
 const sorts=['rank','played','name'].map(s=>`<option value="${s}" ${s===sort?'selected':''}>${esc(t('sort_'+s))}</option>`).join('');
 // A past list shows the club its own rows carry: what the source showed when the list was
 // collected, which is not the club of the list's date. The note above the rows says so.
 const row=p=>{const tot=totals.get(p.id),held=idx.byPlayer.get(p.id)||[],r=rankIn(p),club=past&&r&&r.club_id?r.club_id:listedClub(p).id;
  return `<a class="player-row" href="#player/${encodeURIComponent(p.id)}"><div class="rank-num">${r?r.rank+rankMove(r):'<span class="smalltext">—</span>'}</div><div class="avatar" aria-hidden="true">${esc(initials(p.name))}</div><div class="player-row-main"><div class="listname">${esc(p.name)}</div><div class="listmeta">${esc(clubLine(club,p.id))}</div></div><div class="points">${r?`<b>${r.points==null?'—':esc(fmtPoints(r.points))}</b>${cat==='all'?`<span class="smalltext">${esc(r.category)}${held.length>1?` +${held.length-1}`:''} · ${datefmt(r.date)}</span>`:''}`:`<span class="smalltext">${esc(t('unranked'))}</span>`}</div>${winLoss(tot.played,tot.won)}</a>`;};
 rosterView={rows,row};
 const list=rows.slice(0,count).map(row).join('');
 const cols=`<div class="list-cols" aria-hidden="true"><span class="num">${esc(t('rankShort'))}</span><span></span><span>${esc(t('name'))}</span><span class="num">${esc(t('points'))}</span><span class="num">${esc(t('record'))}</span></div>`;
 const tabs=idx.cats.length?`<div class="subtabs roster-tabs" role="tablist" aria-label="${esc(t('category'))}">${['all',...idx.cats].map((c,i)=>`<button type="button" role="tab" id="roster-tab-${i}" class="subtab ${c===cat?'active':''}" aria-selected="${c===cat}">${esc(c==='all'?t('anyRanking'):c)}</button>`).join('')}</div>`:'';
 const title=cat==='all'?t('playerList'):`${cat} · ${datefmt(shown)}`;
 return `<main class="container main">${crumb([['home',t('home')],['players',t('players')]])}<h1 class="sr-only">${esc(t('players'))}</h1>${sectionSwitch('players')}<div class="searchpanel">${tabs}<div class="filters" style="margin:0"><label class="sr-only" for="search-roster">${esc(t('search'))}</label><input class="control" type="search" id="search-roster" placeholder="${esc(t('search'))}" value="${esc(state.query)}">${dates.length?snapshotPicker(dates,shown,latest):''}<label class="sr-only" for="roster-sort">${esc(t('sortBy'))}</label><select id="roster-sort" class="control">${sorts}</select></div></div>${statusBox()}<div class="list-head"><span class="list-title">${esc(title)}</span><span class="smallmuted" id="roster-count">${rows.length?rosterCount(count,rows.length):''}</span></div>${past&&list?`<p class="source-note roster-note">${esc(t('pastListClubNote'))}</p>`:''}${list?`<div class="player-list is-roster">${cols}${list}</div>`:empty('noPlayers')}${count<rows.length?`<div class="filters roster-more" id="roster-more-bar"><button type="button" class="ghost-btn" id="roster-more">${esc(t('loadMore'))}</button><button type="button" class="ghost-btn" id="roster-all">${esc(t('showAll'))} · ${esc(rosterNum(rows.length))}</button></div>`:''}</main>`;
}
// USATT-style chart of official ranking snapshots. Only published dates are plotted:
// values are never carried forward or interpolated into months without a snapshot.
const fmtPoints=v=>new Intl.NumberFormat(state.lang==='el'?'el-GR':'en-US',{maximumFractionDigits:1}).format(Number(v));
const CHART_RANGES={all:0,'1y':12,'6m':6,'3m':3};
function niceTicks(lo,hi){
 if(lo===hi){const pad=Math.max(1,Math.abs(lo)*0.02);lo-=pad;hi+=pad;}
 const raw=(hi-lo)/5,mag=10**Math.floor(Math.log10(raw)),step=[1,2,2.5,5,10].map(k=>k*mag).find(s=>s>=raw);
 const first=Math.floor(lo/step)*step,last=Math.ceil(hi/step)*step,ticks=[];
 for(let v=first;v<=last+step/2;v+=step)ticks.push(Number(v.toFixed(6)));
 return {ticks,lo:first,hi:last};
}
function monthLabel(ms){const d=new Date(ms);const m=new Intl.DateTimeFormat(state.lang==='el'?'el-GR':'en-GB',{month:'short',timeZone:'UTC'}).format(d).replace('.','');return `${m}'${String(d.getUTCFullYear()).slice(2)}`;}
function monthTicks(t0,t1){
 const s=new Date(t0);let y=s.getUTCFullYear(),m=s.getUTCMonth()+(s.getUTCDate()>1?1:0);const months=[];
 for(let d=Date.UTC(y,m,1);d<=t1;d=Date.UTC(y,++m,1))months.push(d);
 const step=[1,2,3,6,12,24].find(k=>months.length/k<=7)||24;
 return months.filter((_,i)=>i%step===0);
}
// Age categories are filtered views of one federation ranking: a player has one points
// value per date and a separate position in each category. Order categories senior first.
const CATEGORY_ORDER=['Άνδρες','Γυναίκες','Νέοι Άνδρες','Νέες Γυναίκες','Έφηβοι','Νεανίδες','Παίδες','Κορασίδες','Παμπαίδες','Παγκορασίδες','Μίνι Παμπαίδων','Μίνι Παγκορασίδων'];
const categoryRank=c=>{const i=CATEGORY_ORDER.indexOf(c);return i<0?CATEGORY_ORDER.length:i;};
const byCategory=(a,b)=>categoryRank(a)-categoryRank(b)||a.localeCompare(b,'el');
const sortCategories=cats=>[...cats].sort(byCategory);
const seniorFirst=rows=>[...rows].sort((a,b)=>byCategory(a.category,b.category));
function rankingChart(ranks){
 const byDate=new Map();for(const r of ranks){if(!byDate.has(r.date))byDate.set(r.date,[]);byDate.get(r.date).push(r);}
 const scored=r=>r.points!==null&&r.points!==undefined&&r.points!=='';
 // One line across all categories when every date carries a single points value
 // (as TTScore publishes it); otherwise fall back to one category at a time.
 const shared=ranks.every(scored)&&[...byDate.values()].every(rs=>new Set(rs.map(r=>Number(r.points))).size===1);
 const cats=sortCategories(new Set(ranks.map(r=>r.category)));
 const newest=[...byDate.keys()].sort().pop();
 const cat=shared?null:cats.includes(state.chartCat)?state.chartCat:seniorFirst(byDate.get(newest))[0].category;
 const own=shared?[]:ranks.filter(r=>r.category===cat);
 const byPoints=shared||own.every(scored);
 const series=shared?[...byDate.entries()].sort((a,b)=>a[0].localeCompare(b[0])).map(([date,rs])=>({date,value:Number(rs[0].points),rows:seniorFirst(rs)}))
  :own.sort((a,b)=>a.date.localeCompare(b.date)).map(r=>({date:r.date,value:Number(byPoints?r.points:r.rank),rows:[r]}));
 const range=state.chartRange in CHART_RANGES?state.chartRange:'all';
 const day=86400000,toMs=d=>Date.parse(d+'T00:00:00Z'),lastMs=toMs(series[series.length-1].date);
 let start=null;if(CHART_RANGES[range]){const d=new Date(lastMs);d.setUTCMonth(d.getUTCMonth()-CHART_RANGES[range]);start=d.getTime();}
 const shown=series.filter(s=>start===null||toMs(s.date)>=start);
 let t0=start??toMs(shown[0].date),t1=lastMs;if(t0===t1){t0-=15*day;t1+=15*day;}
 const y=niceTicks(Math.min(...shown.map(s=>s.value)),Math.max(...shown.map(s=>s.value)));
 const xPct=ms=>3+94*(ms-t0)/(t1-t0);
 // Points: higher is better. Rank fallback: position 1 sits at the top.
 const yPct=v=>6+88*(byPoints?(y.hi-v):(v-y.lo))/(y.hi-y.lo);
 const num=new Intl.NumberFormat(state.lang==='el'?'el-GR':'en-US',{maximumFractionDigits:1});
 const xt=monthTicks(t0,t1);
 const pts=shown.map(s=>{const i=series.indexOf(s),prev=series[i-1],delta=prev?s.value-prev.value:null,x=xPct(toMs(s.date)),yy=yPct(s.value);
  const change=delta===null||delta===0?'':` (${delta>0?'+':'−'}${num.format(Math.abs(delta))})`;
  const places=s.rows.map(r=>`#${r.rank} · ${r.category}`);
  const label=`${datefmt(s.date)}: ${byPoints?num.format(s.value)+' '+t('points').toLowerCase()+' · ':''}${places.join(', ')}${change}`;
  return {x,yy,html:`<span class="pt" tabindex="0" role="img" aria-label="${esc(label)}" style="left:${x.toFixed(2)}%;top:${yy.toFixed(2)}%"><span class="tip ${x>70?'tip-left':''} ${yy<28?'tip-below':''}">${datefmt(s.date)} : <b>${esc(byPoints?num.format(s.value):'#'+s.value)}</b>${esc(change)}${places.map(p=>`<br>${esc(p)}`).join('')}</span></span><i class="guide" style="top:${yy.toFixed(2)}%"></i>`};});
 const ranges=Object.keys(CHART_RANGES).map(k=>`<button type="button" id="range-${k}" class="${k===range?'active':''}" aria-pressed="${k===range}">${esc(t('range_'+k))}</button>`).join('');
 return `<div class="rchart ${shown.length>36?'dense':''}"><div class="rchart-head"><h3>${esc(t(byPoints?'chartTitle':'chartTitleRank'))}</h3><div class="rchart-ranges" role="group">${ranges}</div></div>${shared?(cats.length>1?`<p class="source-note">${esc(t('sharedPoints'))}: ${esc(cats.join(', '))}</p>`:''):cats.length>1?`<div class="filters"><label for="chart-category">${esc(t('category'))}</label><select id="chart-category" class="control">${cats.map(c=>`<option value="${esc(c)}" ${c===cat?'selected':''}>${esc(c)}</option>`).join('')}</select></div>`:''}<div class="rchart-body"><div class="rchart-ylabel">${esc(t(byPoints?'axisPoints':'axisRank'))}</div><div class="rchart-yaxis">${y.ticks.map(v=>`<span style="top:${yPct(v).toFixed(2)}%">${esc(byPoints?num.format(v):'#'+num.format(v))}</span>`).join('')}</div><div class="rchart-plot">${xt.map(ms=>`<i class="vgrid" style="left:${xPct(ms).toFixed(2)}%"></i>`).join('')}<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><polyline points="${pts.map(p=>`${p.x.toFixed(2)},${p.yy.toFixed(2)}`).join(' ')}" vector-effect="non-scaling-stroke"/></svg>${pts.map(p=>p.html).join('')}</div><div class="rchart-xaxis">${xt.map(ms=>`<span style="left:${xPct(ms).toFixed(2)}%">${esc(monthLabel(ms))}</span>`).join('')}</div></div><p class="source-note">${shown.length}/${series.length} ${esc(t('snapshotsShown'))} · ${esc(t('chartNote'))}</p></div>`;
}
function rankingSection(ranks){
 if(!ranks.length)return `<div class="section-header"><h3>${esc(t('rankHistory'))}</h3></div>${empty('noRankData')}`;
 return `<section class="white-panel rchart-panel">${rankingChart(ranks)}${curveInvite([ranks[0].player_id],'curveOpen')}<details class="rtable"><summary>${esc(t('snapshots'))} · ${ranks.length}</summary>${dataTable(['date','category','rank','points','source'],ranks.map(r=>`<tr><td>${datefmt(r.date)}</td><td>${esc(r.category)}</td><td>#${r.rank}</td><td>${r.points==null?'—':esc(fmtPoints(r.points))}</td><td>${external(r.source_url,t('source'))}</td></tr>`))}</details></section>`;
}
// Ranking curves: the official rankings of up to five athletes on one chart. The athletes are in
// the address, as in head to head, so a comparison is a link: #curves/<id>/<id>/… . "?list=<category>"
// at the end compares positions in that one list; without it the chart shows points, the one value
// an athlete has on a date in every list that holds them. Nothing is kept in the browser.
const CURVE_MAX=5;
// More points than this on one line and only its end and its lone points keep a marker.
const CURVE_DENSE=26;
function curveRoute(route=hashRoute()){
 if(route.view!=='curves')return {ids:[],list:''};
 const cut=route.id.indexOf('?list='),ids=[];
 for(const part of (cut<0?route.id:route.id.slice(0,cut)).split('/')){const id=keptId('players',part);if(part&&playerById.has(id)&&!ids.includes(id)&&ids.length<CURVE_MAX)ids.push(id);}
 return {ids,list:cut<0?'':route.id.slice(cut+6)};
}
const curveHref=(ids,list='')=>'#curves'+ids.map(id=>'/'+encodeURIComponent(id)).join('')+(list&&ids.length?'?list='+encodeURIComponent(list):'');
// The way in from a profile's ranking chart and from head to head.
const curveInvite=(ids,label)=>`<p class="curve-invite"><a class="text-link" href="${esc(curveHref(ids))}">${esc(t(label))} →</a></p>`;
// An athlete's ranking rows. The portable page holds every list. The hosted page holds only the
// newest lists: the rest is in the athlete's own file, the one their profile loads, so a comparison
// asks for one such file per athlete and for nothing else. While a file is on its way the answer is
// 'pending', and 'failed' when it could not be read.
const curveStore=new Map();
function curveRows(id){
 if(curveStore.has(id)){const held=curveStore.get(id);curveStore.delete(id);curveStore.set(id,held);return held;}
 const keep=rows=>{if(curveStore.size>=24)curveStore.delete(curveStore.keys().next().value);curveStore.set(id,rows);return rows;};
 const parts=db.meta.partitions;
 if(!parts)return keep(db.rankings.filter(r=>r.player_id===id));
 const part=parts.player?.[id];
 if(!part)return keep([]);
 const read=payload=>{const rows=payload.rankings===undefined?[]:unpackRankings(payload.rankings);if(!rows)throw new Error('Invalid ranking file');return rows.filter(r=>r.player_id===id);};
 // A profile opened just before has the file already.
 if(resultCache.has(part)){try{return keep(read(resultCache.get(part)));}catch{return keep('failed');}}
 keep('pending');
 fetch(part).then(response=>{if(!response.ok)throw new Error('Ranking request failed');return response.json();})
  .then(payload=>{curveStore.set(id,read(payload));}).catch(()=>{curveStore.set(id,'failed');}).then(()=>{
   // A file that arrives after the visitor has moved on is kept and redraws nothing.
   if(!curveRoute().ids.includes(id))return;
   const active=document.activeElement;
   if(active&&active.id)focusRerender(active.id);else render();
  });
 return 'pending';
}
// The dates a list was published on, as the page knows them without any athlete's file.
const curveDatesCache=new Map();
function curveDates(cat){if(!curveDatesCache.has(cat))curveDatesCache.set(cat,snapshotDates(cat));return curveDatesCache.get(cat);}
// One athlete's line, oldest first. Points: one value per date (were two lists of a date ever to
// differ, the most senior one is shown). A list: the position in it. A date joins the one before
// it only when no list the athlete was in at either end came out in between: where the athlete is
// missing from a published list the line stops, and nothing is drawn across the gap.
function curveSeries(rows,list,published){
 const byDate=new Map();
 for(const r of rows){
  if(list?r.category!==list:r.points===null||r.points===undefined||r.points==='')continue;
  if(!byDate.has(r.date))byDate.set(r.date,[]);
  byDate.get(r.date).push(r);
 }
 const points=[...byDate.entries()].sort((a,b)=>String(a[0]).localeCompare(String(b[0]))).map(([date,held])=>{const lists=seniorFirst(held);return {date,rows:lists,value:Number(list?lists[0].rank:lists[0].points)};})
  .filter(p=>Number.isFinite(p.value)&&Number.isFinite(Date.parse(p.date+'T00:00:00Z')));
 points.forEach((p,i)=>{const prev=points[i-1];p.joined=!!prev&&![...new Set([...prev.rows,...p.rows].map(r=>r.category))].some(c=>published(c).some(d=>d>prev.date&&d<p.date));});
 return points;
}
// What tells one athlete's line from another's without colour: its dash pattern and its marker.
const CURVE_SHAPES=['<circle cx="17" cy="6" r="4"/>','<rect x="13" y="2" width="8" height="8"/>','<path d="M17 1l5.4 9.6H11.6z"/>','<path d="M17 .6l5.4 5.4-5.4 5.4-5.4-5.4z"/>','<circle class="hollow" cx="17" cy="6" r="3.3"/>'];
const curveKey=slot=>`<svg class="curve-key cv${slot}" viewBox="0 0 34 12" aria-hidden="true"><line x1="1" y1="6" x2="33" y2="6"/>${CURVE_SHAPES[slot]}</svg>`;
// The field takes the id and the typed text of head to head's first search, so this page needs no
// listeners of its own: typing redraws the results and Enter picks the first athlete listed.
// Athletes in the latest ranking come first, then those with more matches.
function curveSearch(ids,list){
 const q=state.h2hQuery1.trim(),label=t('curveAdd'),ranked=rankingIndex().byPlayer;
 const byReg=/^\d+$/.test(q)?playerById.get(keptId('players','httf-'+q)):null;
 const hits=q?[...(byReg?[byReg]:[]),...db.players.filter(p=>p!==byReg&&searchHit(p,q)).sort((a,b)=>(ranked.has(a.id)?0:1)-(ranked.has(b.id)?0:1)||playerTotals(b.id).played-playerTotals(a.id).played||a.name.localeCompare(b.name,'el'))].filter(p=>!ids.includes(p.id)).slice(0,8):[];
 const where=p=>{const r=(ranked.get(p.id)||[])[0];return [clubLine(listedClub(p).id,p.id),r?`#${r.rank} ${r.category}`:''].filter(Boolean).join(' · ');};
 const results=q?`<div class="h2h-results" role="region" aria-label="${esc(t('results'))}">${hits.length?hits.map(p=>`<a class="search-hit" href="${esc(curveHref([...ids,p.id],list))}"><span class="listname">${esc(p.name)}</span><span class="listmeta">${esc(where(p))}</span></a>`).join(''):`<p class="search-none">${esc(t('tableEmpty'))}</p>`}</div>`:'';
 return `<div class="h2h-side curve-add"><label class="sr-only" for="h2h-search1">${esc(label)}</label><input class="control" type="search" id="h2h-search1" autocomplete="off" placeholder="${esc(label)}: ${esc(t('nameOrReg'))}" value="${esc(state.h2hQuery1)}">${results}</div>`;
}
// The chart and its tables, once every athlete's rows are here.
function curvePanel(athletes,list,cats){
 const ids=athletes.map(a=>a.id),lists=new Map();
 // A list's dates: the ones the page knows, and any on which an athlete shown here was in it.
 const published=cat=>{if(!lists.has(cat)){const dates=new Set(curveDates(cat));for(const a of athletes)for(const r of a.rows)if(r.category===cat)dates.add(r.date);lists.set(cat,[...dates]);}return lists.get(cat);};
 for(const a of athletes)a.series=curveSeries(a.rows,list,published);
 const drawn=athletes.filter(a=>a.series.length),num=new Intl.NumberFormat(state.lang==='el'?'el-GR':'en-US',{maximumFractionDigits:1});
 const say=v=>list?'#'+num.format(v):num.format(v);
 const who=a=>`<span class="curve-who">${curveKey(a.slot)}${link('#player/'+encodeURIComponent(a.id),a.name)}</span>`;
 // Best and most only: the latest value and the highest one, never a lowest or a fall.
 const summary=dataTable(list?['name','curveLatest','curveBestRank']:['name','curveLists','curveLatest','curveBest'],athletes.map(a=>{
  if(!a.series.length)return `<tr><td>${who(a)}</td><td colspan="${list?2:3}">${esc(t(a.rows.length&&list?'curveNotInList':'curveNoRank'))}</td></tr>`;
  const last=a.series[a.series.length-1];let best=a.series[0];
  for(const p of a.series)if(list?p.value<best.value:p.value>best.value)best=p;
  const cell=p=>`<td><strong>${esc(say(p.value))}</strong> · ${datefmt(p.date)}</td>`;
  return `<tr><td>${who(a)}</td>${list?'':`<td>${last.rows.map(r=>`#${esc(r.rank)} ${esc(r.category)}`).join(' · ')}</td>`}${cell(last)}${cell(best)}</tr>`;}));
 const measure=cats.length?`<div class="curve-measure" role="group" aria-label="${esc(t('curveMeasure'))}"><a class="chip ${list?'':'active'}" href="${esc(curveHref(ids))}"${list?'':' aria-current="true"'}>${esc(t('axisPoints'))}</a><span class="smalltext">${esc(t('curvePositionIn'))}</span>${cats.map(c=>`<a class="chip ${c===list?'active':''}" href="${esc(curveHref(ids,c))}"${c===list?' aria-current="true"':''}>${esc(c)}</a>`).join('')}</div>`:'';
 if(!drawn.length)return `<section class="white-panel rchart-panel curve-panel">${measure}${summary}</section>`;
 const range=state.chartRange in CHART_RANGES?state.chartRange:'all',day=86400000,toMs=d=>Date.parse(d+'T00:00:00Z');
 const lastMs=Math.max(...drawn.map(a=>toMs(a.series[a.series.length-1].date)));
 let start=null;if(CHART_RANGES[range]){const d=new Date(lastMs);d.setUTCMonth(d.getUTCMonth()-CHART_RANGES[range]);start=d.getTime();}
 for(const a of drawn){
  a.shown=a.series.filter(p=>start===null||toMs(p.date)>=start);a.at=new Map(a.shown.map(p=>[p.date,p]));a.runs=[];
  a.shown.forEach((p,i)=>{if(i&&p.joined)a.runs[a.runs.length-1].push(p);else a.runs.push([p]);});
  // A point with no line to either side must be seen, and so must the end of each line.
  a.loud=new Set(a.runs.filter(run=>run.length===1).map(run=>run[0].date));
  if(a.shown.length)a.loud.add(a.shown[a.shown.length-1].date);
 }
 const dates=[...new Set(drawn.flatMap(a=>a.shown.map(p=>p.date)))].sort(),total=new Set(drawn.flatMap(a=>a.series.map(p=>p.date))).size;
 const values=drawn.flatMap(a=>a.shown.map(p=>p.value));
 let t0=start??toMs(dates[0]),t1=lastMs;if(t0===t1){t0-=15*day;t1+=15*day;}
 const y=niceTicks(Math.min(...values),Math.max(...values));
 // Positions are whole numbers from 1; the first place sits at the top.
 const ticks=list?[...new Set([...(y.lo<1?[1]:[]),...y.ticks.filter(v=>v>=1&&Number.isInteger(v))])]:y.ticks;
 const xPct=ms=>3+94*(ms-t0)/(t1-t0),yPct=v=>6+88*(list?v-y.lo:y.hi-v)/(y.hi-y.lo);
 const xt=monthTicks(t0,t1),dense=drawn.some(a=>a.shown.length>CURVE_DENSE);
 const lines=drawn.map(a=>a.runs.filter(run=>run.length>1).map(run=>`<polyline class="curve-line cv${a.slot}" points="${run.map(p=>`${xPct(toMs(p.date)).toFixed(2)},${yPct(p.value).toFixed(2)}`).join(' ')}" vector-effect="non-scaling-stroke"/>`).join('')).join('');
 // One strip per published date: pointing at it names every athlete's value on that date.
 const xs=dates.map(d=>xPct(toMs(d)));
 const strips=dates.map((d,i)=>{
  const x=xs[i],left=Math.max(i?(xs[i-1]+x)/2:0,x-4),right=Math.min(i<dates.length-1?(x+xs[i+1])/2:100,x+4),at=(x-left)/(right-left)*100,here=drawn.filter(a=>a.at.has(d));
  const marks=here.map(a=>`<i class="curve-mark cv${a.slot}${dense&&!a.loud.has(d)?' quiet':''}" style="left:${at.toFixed(1)}%;top:${yPct(a.at.get(d).value).toFixed(2)}%"></i>`).join('');
  const tip=here.map(a=>{const p=a.at.get(d),rest=list?(p.rows[0].points==null?'':`${num.format(Number(p.rows[0].points))} ${lower(t('points'))}`):p.rows.map(r=>`#${r.rank} ${r.category}`).join(', ');
   return `<span class="curve-tiprow"><i class="curve-mark cv${a.slot}"></i><span>${esc(a.name)}: <b>${esc(say(p.value))}</b>${rest?' · '+esc(rest):''}</span></span>`;}).join('');
  return `<span class="curve-col" style="left:${left.toFixed(2)}%;width:${(right-left).toFixed(2)}%"><i class="curve-guide" style="left:${at.toFixed(1)}%"></i>${marks}<span class="curve-tip" style="${x>55?`--wide-left:auto;--wide-right:calc(${(100-at).toFixed(1)}% + 12px);--narrow-left:${(-left/(right-left)*100).toFixed(1)}%;--narrow-right:auto`:`--wide-left:calc(${at.toFixed(1)}% + 12px);--wide-right:auto;--narrow-left:auto;--narrow-right:${((right-100)/(right-left)*100).toFixed(1)}%`}"><b>${datefmt(d)}</b>${tip}</span></span>`;}).join('');
 const ranges=Object.keys(CHART_RANGES).map(k=>`<button type="button" id="range-${k}" class="${k===range?'active':''}" aria-pressed="${k===range}">${esc(t('range_'+k))}</button>`).join('');
 const ranked=athletes.filter(a=>a.rows.length),apart=!list&&ranked.length>1&&!cats.some(c=>ranked.every(a=>a.rows.some(r=>r.category===c)));
 const absent=`<span aria-hidden="true">—</span><span class="sr-only">${esc(t('curveNotListed'))}</span>`;
 const table=`<details class="rtable" open><summary>${esc(t('curveValues'))} · ${dates.length}</summary><div class="table-wrap curve-values"><table><thead><tr><th scope="col">${esc(t('date'))}</th>${drawn.map(a=>`<th scope="col"><span class="curve-who">${curveKey(a.slot)}${esc(a.name)}</span></th>`).join('')}</tr></thead><tbody>${[...dates].reverse().map(d=>`<tr><td>${datefmt(d)}</td>${drawn.map(a=>`<td>${a.at.has(d)?esc(say(a.at.get(d).value)):absent}</td>`).join('')}</tr>`).join('')}</tbody></table></div></details>`;
 return `<section class="white-panel rchart-panel curve-panel"><div class="rchart curve-chart"><div class="rchart-head"><h3>${esc(list?`${t('chartTitleRank')} · ${list}`:t('chartTitle'))}</h3><div class="rchart-ranges" role="group">${ranges}</div></div>${measure}<div class="rchart-body" role="img" aria-label="${esc(`${t('curveAlt')} ${drawn.map(a=>a.name).join(', ')}`)}"><div class="rchart-ylabel">${esc(t(list?'axisRank':'axisPoints'))}</div><div class="rchart-yaxis">${ticks.map(v=>`<span style="top:${yPct(v).toFixed(2)}%">${esc(say(v))}</span>`).join('')}</div><div class="rchart-plot">${xt.map(ms=>`<i class="vgrid" style="left:${xPct(ms).toFixed(2)}%"></i>`).join('')}<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">${lines}</svg>${strips}</div><div class="rchart-xaxis">${xt.map(ms=>`<span style="left:${xPct(ms).toFixed(2)}%">${esc(monthLabel(ms))}</span>`).join('')}</div></div><p class="source-note">${dates.length}/${total} ${esc(t('snapshotsShown'))} · ${esc(t('chartNote'))} ${esc(t('curveGapNote'))}${list?'':' '+esc(t('curvePointsNote'))}</p>${apart?`<p class="source-note">${esc(t('curveNoCommon'))}</p>`:''}</div>${summary}${table}</section>`;
}
function curvePage(){
 const {ids,list:asked}=curveRoute();
 const athletes=ids.map((id,slot)=>({id,slot,name:getPlayer(id).name,rows:curveRows(id)}));
 const waiting=athletes.some(a=>a.rows==='pending'),failed=athletes.some(a=>a.rows==='failed'),loaded=!waiting&&!failed;
 const cats=loaded?sortCategories(new Set(athletes.flatMap(a=>a.rows.map(r=>r.category)))):[];
 // A list none of these athletes was ever in is not compared: the chart shows points instead.
 const list=loaded&&!cats.includes(asked)?'':asked;
 const chips=athletes.map(a=>`<li class="curve-chip">${curveKey(a.slot)}${link('#player/'+encodeURIComponent(a.id),a.name,'listname')}<a class="curve-drop" href="${esc(curveHref(ids.filter(id=>id!==a.id),list))}" aria-label="${esc(t('curveRemove'))} ${esc(a.name)}" title="${esc(t('curveRemove'))} ${esc(a.name)}"><span aria-hidden="true">×</span></a></li>`).join('');
 const hint=!ids.length?t('h2hHint'):ids.length===1?t('curveOne'):ids.length>=CURVE_MAX?t('curveFull'):'';
 const pick=`<div class="white-panel curve-pick">${chips?`<ul class="curve-chosen" aria-label="${esc(t('players'))}">${chips}</ul>`:''}${ids.length<CURVE_MAX?curveSearch(ids,list):''}${hint?`<p class="source-note">${esc(hint)}</p>`:''}${ids.length===2?`<p class="curve-invite">${link(h2hHref(ids[0],ids[1]),t('curveToH2h')+' →')}</p>`:''}</div>`;
 const body=!ids.length?'':failed?`<div class="white-panel" role="alert"><p>${esc(t('curveFailed'))}</p><button class="ghost-btn" id="archive-reload">${esc(t('curveReload'))}</button></div>`
  :waiting?`<div class="white-panel" role="status"><p>${esc(t('curveLoading'))}</p></div>`:curvePanel(athletes,list,cats);
 return `<main class="container main">${crumb([['home',t('home')],['h2h',t('h2h')],['curves',t('curveTitle')]])}<div class="paneltop"><div><span class="kicker">${esc(t('fromSource'))}</span><h1 class="pagetitle">${esc(t('curveTitle'))}</h1><p>${esc(t('curveIntro'))}</p></div></div>${pick}${body}</main>`;
}
// Each page names itself in the tab, the history and bookmarks.
function pageTitle(route){
 const named={event:eventById,player:playerById,club:clubById}[route.view];
 let name='404';
 if(named)name=(named.get(route.id)||{}).name||'404';
 else if(route.view==='h2h'){const pair=h2hIds(route).filter(Boolean).map(id=>getPlayer(id).name).join(' – ');name=pair?`${pair} · ${t('h2h')}`:t('h2h');}
 else if(route.view==='curves'){const names=curveRoute(route).ids.map(id=>getPlayer(id).name).join(' – ');name=names?`${names} · ${t('curveTitle')}`:t('curveTitle');}
 else if(route.view==='records')name=!route.id?t('records'):recordSeasonKnown(route.id)?`${route.id} · ${t('records')}`:'404';
 else if(['events','players','clubs','rankings','about'].includes(route.view)||(route.view==='feedback'&&feedbackOn()))name=t(route.view);
 else if(route.view==='home')return `${SITE_TITLE} — ${t('homeTitle')}`;
 return `${name} · ${SITE_TITLE}`;
}
function render(){document.documentElement.lang=state.lang;const route=hashRoute();document.title=pageTitle(route);if(route.view!=='feedback')fb.from=location.hash||'#home';if(prepareResults(route))return;const views={home:landing,events:eventsPage,players:playersPage,clubs:()=>rosterPage('clubs'),rankings:rankingsPage,h2h:h2hPage,curves:curvePage,about:aboutPage,records:recordsPage,...(feedbackOn()?{feedback:feedbackPage}:{})};const content=views[route.view]?views[route.view]():route.view==='event'?eventPage(route.id):route.view==='player'?playerPage(route.id):route.view==='club'?clubPage(route.id):notFound();const typing=searchCaret();app.innerHTML=header()+updateNotice()+content+footer();navFit();if(typing!==null){const box=document.getElementById('search-all');if(box&&box.focus){box.focus();if(box.setSelectionRange)box.setSelectionRange(typing,typing);}}if(rosterScroll!==null&&route.view==='players'){const y=rosterScroll;rosterScroll=null;window.scrollTo({top:y,behavior:'instant'});}if(placeScroll!==null){const y=placeScroll;placeScroll=null;window.scrollTo({top:y,behavior:'instant'});}}
window.addEventListener('hashchange',()=>{state.findOpen=false;state.findQuery='';state.profileAll='';state.page=0;state.phaseFilter='all';state.query='';state.season='all';state.type='all';state.withResults=true;state.eventTab='';state.eventPlayer='';state.eventCategory='all';state.profileKind='all';state.clubSeason='';state.rosterCat='';state.rosterSort='';state.rosterDate='';state.rosterShown=0;state.rosterKey='';rosterScroll=null;placeScroll=null;state.chartRange='all';state.chartCat='';state.h2hQuery1='';state.h2hQuery2='';if(fb.status==='sent')fb.status='idle';fb.error='';const held=typeof history!=='undefined'&&history.state||{},back=held.roster,place=held.place;if(back&&hashRoute().view==='players'){Object.assign(state,{rosterCat:back.cat||'',rosterDate:back.date||'',rosterSort:back.sort||'',query:back.query||'',rosterShown:Number(back.shown)||0,rosterKey:null});rosterScroll=Number(back.y)||0;}
 // The entry's own saved place, and only a value of the kind the page keeps there; each page
 // still checks that the season, tab or page number it is given exists.
 else if(place&&place.hash===location.hash&&place.s&&typeof place.s==='object'){for(const k of PLACE_KEYS)if(typeof place.s[k]===typeof state[k])state[k]=place.s[k];placeScroll=Number(place.y)||0;}
 // behavior 'instant': the stylesheet scrolls smoothly, which would show the new page sliding up.
 else window.scrollTo({top:0,behavior:'instant'});render();});
function focusRerender(id){const el=document.getElementById(id);const start=el&&typeof el.selectionStart==='number'?el.selectionStart:undefined;render();const next=document.getElementById(id);if(next){next.focus();if(start!==undefined)next.setSelectionRange(start,start)}}
document.addEventListener('input',e=>{if(e.target.matches('#search-events,#search-roster,#search-rankings,#search-home')){state.page=0;state.query=e.target.value;focusRerender(e.target.id)}else if(e.target.matches('#search-all')){
 // Only the results are drawn again: the page under the panel can be a long one, and stays as it is.
 state.findQuery=e.target.value;const box=document.getElementById('search-all-results');if(box)box.innerHTML=searchResults(state.findQuery,true);else focusRerender('search-all');}
 else if(e.target.matches('#h2h-search1,#h2h-search2')){state[e.target.id==='h2h-search1'?'h2hQuery1':'h2hQuery2']=e.target.value;focusRerender(e.target.id)}else if(e.target.matches('#fb-message,#fb-email,#fb-website')){fb[{'fb-message':'message','fb-email':'email','fb-website':'trap'}[e.target.id]]=e.target.value}});
// Escape closes the header's search panel. Enter in a search for anything opens the first result,
// and in a head-to-head search picks the first athlete listed.
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'&&state.findOpen){searchToggle(false);return;}
 if(e.key!=='Enter'||!e.target.matches)return;
 const within=e.target.matches('#h2h-search1,#h2h-search2')?'.h2h-results a':e.target.matches('#search-all,#search-home')?'.searchresults a':'';
 const first=within&&e.target.parentElement&&e.target.parentElement.querySelector(within);
 if(first){e.preventDefault();placeSave();location.hash=first.getAttribute('href');}
});
// Scrolling the menu sideways, or a change of the window's width, moves the fades with it.
document.addEventListener('scroll',e=>{if(e.target&&e.target.id==='main-nav')navEdges(e.target);},true);
window.addEventListener('resize',()=>{const nav=document.getElementById('main-nav');if(nav&&nav.classList)navEdges(nav);});
document.addEventListener('submit',e=>{if(e.target.id==='feedback-form'){e.preventDefault();sendFeedback()}});
document.addEventListener('change',e=>{if(e.target.id==='fb-topic'){if(FEEDBACK_TOPICS.includes(e.target.value))fb.topic=e.target.value;return;}state.page=0;if(e.target.id==='phase-filter'){state.phaseFilter=e.target.value;render()}if(e.target.id==='ranking-date'){state.rankDate=e.target.value;render()}if(e.target.id==='season-filter'){state.season=e.target.value;render()}if(e.target.id==='type-filter'){state.type=e.target.value;render()}if(e.target.id==='results-only'){state.withResults=!!e.target.checked;render()}if(e.target.id==='event-category'){state.eventCategory=e.target.value;render()}if(e.target.id==='club-season'){state.clubSeason=e.target.value;render()}if(e.target.id==='roster-year'||e.target.id==='roster-month'){const cat=rosterCategory(),dates=snapshotDates(cat);const pick=e.target.id==='roster-month'?e.target.value:dates.find(d=>d.startsWith(e.target.value));if(pick){state.rosterCat=cat;state.rosterDate=pick===rankingIndex().latestDate.get(cat)?'':pick;render()}}if(e.target.id==='roster-sort'){state.rosterSort=e.target.value;render()}if(e.target.id==='chart-category'){state.chartCat=e.target.value;render()}if(e.target.id==='ranking-category'){state.rankCategory=e.target.value;state.rankDate='latest';render()}});
document.addEventListener('click',e=>{if(e.target.closest('#search-open')){searchToggle(!state.findOpen);return;}if(e.target.closest('#search-close')){searchToggle(false);return;}
 // A shortcut scrolls its section to just under the header, which stays in view, and moves the
 // keyboard's place there with it.
 const jump=e.target.closest('[data-jump]');
 if(jump){const el=document.getElementById(jump.getAttribute('data-jump'));
  if(el&&el.getBoundingClientRect){const bar=typeof document.querySelector==='function'?document.querySelector('.topbar'):null;
   window.scrollTo({top:Math.max(0,el.getBoundingClientRect().top+(window.scrollY||0)-(bar?bar.offsetHeight:0)-12)});
   if(el.setAttribute&&el.focus){el.setAttribute('tabindex','-1');el.focus({preventScroll:true});}}
  return;}
 // "Show all" opens a list for good; the keyboard's place moves to the first row that was added.
 const all=e.target.closest('[data-show-all]');
 if(all){const key=all.getAttribute('data-show-all');
  if(CLIP_KEYS.includes(key)&&!clipOpen(key)){state.profileAll=[...String(state.profileAll||'').split(' ').filter(k=>CLIP_KEYS.includes(k)),key].join(' ');render();
   const first=typeof document.querySelector==='function'?document.querySelector(`[data-clip="${key}"] [data-extra] a`):null;if(first&&first.focus)first.focus({preventScroll:true});}
  return;}
 if(e.target.closest('#roster-more')||e.target.closest('#roster-all')){rosterGrow(!!e.target.closest('#roster-all'));return;}if(e.target.closest('a[href]'))placeSave();const star=e.target.closest('[data-follow]');if(star){followPressed(star);return;}if(e.target.closest('#follow-all-players')||e.target.closest('#follow-all-clubs')){state.followAll=!state.followAll;render();return;}if((e.target.closest('#archive-reload')||e.target.closest('#archive-update'))){location.reload();return;}if(e.target.closest('#fb-again')){fb.status='idle';render();return;}if(e.target.closest('#page-prev')){state.page--;render()}if(e.target.closest('#roster-latest')){state.rosterDate='';state.page=0;render();return;}const rosterTabs=['all',...rankingIndex().cats];for(let i=0;i<rosterTabs.length;i++)if(e.target.closest('#roster-tab-'+i)){state.rosterCat=rosterTabs[i];state.rosterDate='';state.rosterSort='';state.page=0;render();return;}for(const k of ['standings','players','matches','doubles','fixtures','historyTab','walkoverTab'])if(e.target.closest('#tab-'+k)){state.eventTab=k;state.page=0;render();return;}for(const k of ['all','1y','6m','3m'])if(e.target.closest('#range-'+k)){state.chartRange=k;render();return;}for(const k of ['all','individual','team'])if(e.target.closest('#scope-'+k)){state.profileKind=k;state.page=0;render();return;}const kindChip=e.target.closest('[data-kind]');if(kindChip){state.type=kindChip.getAttribute('data-kind');state.page=0;render();return;}const pick=e.target.closest('[data-event-player]');if(pick){state.eventPlayer=pick.getAttribute('data-event-player');state.eventTab='matches';state.phaseFilter='all';state.page=0;render();window.scrollTo({top:0,behavior:'instant'});return;}if(e.target.closest('#page-next')){state.page++;render()}if(e.target.closest('#lang-switch')){state.lang=state.lang==='el'?'en':'el';try{localStorage.setItem('tt_lang',state.lang)}catch{}render()}if(e.target.closest('#theme-switch')){state.theme=nextTheme();try{if(state.theme)localStorage.setItem(THEME_KEY,state.theme);else localStorage.removeItem(THEME_KEY)}catch{}applyTheme();focusRerender('theme-switch')}});
applyTheme();
render();
if(db.meta.partitions&&db.meta.release_id&&typeof setInterval==='function'){
 setInterval(checkForUpdate,5*60*1000);
 checkForUpdate();
}
// Last, so that nothing about the counter can keep the page from working.
countVisit();
loadVisitTotal();
})();
