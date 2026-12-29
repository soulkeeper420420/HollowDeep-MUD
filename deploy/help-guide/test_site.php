<?php
declare(strict_types=1);
require __DIR__.'/field-guide-search.php';
function ensure(bool $ok):void{if(!$ok)throw new RuntimeException('Field guide test failed');}
$rows=hd_field_topics(__DIR__.'/topics.json');ensure(count($rows)===9);
ensure(hd_field_query(['bad'])===null);
ensure(hd_field_query('<script>')===null);
ensure(hd_field_query(str_repeat('x',65))===null);
ensure(hd_field_query('  FISHing  ')==='fishing');
ensure(hd_field_distance('fihs','fish')===1);
ensure(hd_field_find($rows,'faction')[0]['id']==='regional-factions');
ensure(hd_field_find($rows,'','Progression')[0]['id']==='regional-factions');
ensure(hd_field_find($rows,'fihsing')[0]['id']==='crafts');
ensure(hd_field_find($rows,'provsions')[0]['id']==='survival');
ensure(hd_field_find($rows,'map compass')[0]['id']==='travel');
ensure(hd_field_find($rows,'','Professions')[0]['id']==='crafts');
ensure(hd_field_find($rows,'zzzzzzzz')===[]);
ensure(hd_field_find($rows,'fish','Essentials')===[]);
echo "FIELD_GUIDE_WEBSITE_SEARCH_AND_VALIDATION_OK\n";
