<?php
declare(strict_types=1);
// Standalone deterministic searches over a finite checked-in public catalog.
function hd_field_query(mixed $value): ?string {
    if (!is_string($value) || strlen($value)>64 || preg_match('/[^a-zA-Z0-9 _-]/D',$value)) return null;
    return trim(strtolower(preg_replace('/ +/',' ',$value) ?? ''));
}
function hd_field_topics(string $path): array {
    if (!is_file($path) || is_link($path) || filesize($path)>32768) return [];
    try{$rows=json_decode(file_get_contents($path),true,16,JSON_THROW_ON_ERROR);}
    catch(Throwable $e){return [];}
    if(!is_array($rows)||!array_is_list($rows)||count($rows)>20)return [];
    $seen=[];
    foreach($rows as $r){
        if(!is_array($r)||array_diff(['id','title','category','keywords','summary','steps'],array_keys($r))||!is_string($r['id'])||!preg_match('/^[a-z]{3,20}$/D',$r['id'])||isset($seen[$r['id']]))return [];
        $seen[$r['id']]=true;
        foreach(['title','category','summary'] as $k)if(!is_string($r[$k])||strlen($r[$k])>400)return [];
        if(!is_array($r['keywords'])||!array_is_list($r['keywords'])||count($r['keywords'])>30||!is_array($r['steps'])||!array_is_list($r['steps'])||count($r['steps'])>10)return [];
        foreach($r['keywords'] as $k)if(!is_string($k)||strlen($k)>31)return [];
        foreach($r['steps'] as $v)if(!is_array($v)||!array_is_list($v)||count($v)!==2||!is_string($v[0])||!is_string($v[1])||strlen($v[0])>80||strlen($v[1])>400)return [];
    }
    return $rows;
}
function hd_field_distance(string $a,string $b): int {
    $n=strlen($a);$m=strlen($b);
    if($n>31||$m>31)return 100;
    $d=array_fill(0,$n+1,array_fill(0,$m+1,0));
    for($i=0;$i<=$n;$i++)$d[$i][0]=$i;
    for($j=0;$j<=$m;$j++)$d[0][$j]=$j;
    for($i=1;$i<=$n;$i++)for($j=1;$j<=$m;$j++){
        $d[$i][$j]=min($d[$i-1][$j]+1,$d[$i][$j-1]+1,$d[$i-1][$j-1]+($a[$i-1]!==$b[$j-1]?1:0));
        if($i>1&&$j>1&&$a[$i-1]===$b[$j-2]&&$a[$i-2]===$b[$j-1])$d[$i][$j]=min($d[$i][$j],$d[$i-2][$j-2]+1);
    }
    return $d[$n][$m];
}
function hd_field_score(string $q,string $word): int {
    if($q===$word)return 0;
    $n=strlen($q);$m=strlen($word);
    if($n<2)return 10000;
    if(str_starts_with($word,$q))return 10+max(0,$m-$n);
    if($n>=3&&str_contains($word,$q))return 60+max(0,$m-$n);
    if($n<3||abs($m-$n)>($n<6?1:2))return 10000;
    $d=hd_field_distance($q,$word);
    return $d<=($n<6?1:2)?100*$d+abs($n-$m):10000;
}
function hd_field_find(array $rows,string $q,string $group=''):array {
    $rank=[];
    foreach($rows as $i=>$r){
        if($group!==''&&$r['category']!==$group)continue;
        if($q===''){$rank[]=[$i,0,$r];continue;}
        $words=array_merge([$r['id']],$r['keywords'],preg_split('/[^a-z0-9_-]+/',strtolower($r['title']),-1,PREG_SPLIT_NO_EMPTY)?:[]);
        $score=0;$matched=true;
        foreach(explode(' ',$q) as $term){
            $best=10000;
            foreach($words as $w)$best=min($best,hd_field_score($term,strtolower($w)));
            if($best>=10000){$matched=false;break;}
            $score+=$best;
        }
        if($matched)$rank[]=[$i,$score,$r];
    }
    usort($rank,static fn($a,$b)=>($a[1]<=>$b[1])?:($a[0]<=>$b[0]));
    return array_column($rank,2);
}
