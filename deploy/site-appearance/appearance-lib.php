<?php
declare(strict_types=1);
// Shared, validated website appearance settings. No credentials or game data.
const HD_APPEARANCE_DIR = '/var/lib/hollowdeep-appearance';
const HD_APPEARANCE_PALETTES = [
    'forest'=>['#111a15','#1e2b22','#f4ecd8','#dcc28a'],
    'ocean'=>['#102334','#17394d','#f0f8ff','#83d6e9'],
    'midnight'=>['#10131c','#202537','#eef0fa','#c7b4ff'],
    'parchment'=>['#f1e4c6','#fff6df','#30271a','#75451c'],
    'contrast'=>['#080808','#161616','#ffffff','#ffdf00'],
];
const HD_APPEARANCE_OPTIONS = [
    'theme'=>['forest','ocean','midnight','parchment','contrast','custom'],
    'font'=>['system','serif','mono'],'density'=>['compact','comfortable','spacious'],
    'font_size'=>['normal','large','extra'],'layout'=>['one','two','wide'],
    'map_depth'=>['1','2','3','4'],'map_labels'=>['names','ids','both'],
    'map_directions'=>['on','off'],'map_size'=>['small','normal','large'],
];
function hd_appearance_default(): array {
    return ['theme'=>'custom','font'=>'serif','density'=>'comfortable','font_size'=>'normal','layout'=>'two',
        'map_depth'=>'2','map_labels'=>'names','map_directions'=>'on','map_size'=>'normal',
        'background'=>'#0d0b14','surface'=>'#171320','text'=>'#f1edf4','accent'=>'#d8b67b',
        'site_title'=>'HollowDeep','site_tagline'=>'The Realm Below'];
}
function hd_appearance_validate(array $p): array {
    if(array_diff_key(hd_appearance_default(),$p)||array_diff_key($p,hd_appearance_default()))throw new InvalidArgumentException('Unexpected appearance fields');
    foreach(HD_APPEARANCE_OPTIONS as $key=>$options)if(!is_string($p[$key])||!in_array($p[$key],$options,true))throw new InvalidArgumentException('Invalid setting');
    foreach(['background','surface','text','accent'] as $key){
        if(!is_string($p[$key])||!preg_match('/\A#[0-9a-fA-F]{6}\z/D',$p[$key]))throw new InvalidArgumentException('Invalid color');
        $p[$key]=strtolower($p[$key]);
    }
    foreach(['site_title'=>48,'site_tagline'=>72] as $key=>$limit){
        if(!is_string($p[$key])||strlen($p[$key])>$limit||!preg_match('//u',$p[$key])||preg_match('/[\x00-\x1f\x7f]/',$p[$key]))throw new InvalidArgumentException('Invalid branding text');
        $p[$key]=trim($p[$key]);
    }
    if($p['site_title']==='')throw new InvalidArgumentException('Website title is required');
    return $p;
}
function hd_appearance_read(string $dir=HD_APPEARANCE_DIR): ?array {
    $path=$dir.'/site.json';
    if(is_link($dir)||is_link($path)||!is_file($path)||filesize($path)>4096)return null;
    try {
        $raw=file_get_contents($path,false,null,0,4097);
        if(!is_string($raw)||strlen($raw)>4096)return null;
        $p=json_decode($raw,true,32,JSON_THROW_ON_ERROR);
        return is_array($p)?hd_appearance_validate($p):null;
    }catch(Throwable $e){return null;}
}
function hd_appearance_revision(string $dir=HD_APPEARANCE_DIR): string {
    $path=$dir.'/site.json';
    if(!file_exists($path)&&!is_link($path))return str_repeat('0',64);
    if(is_link($path)||!is_file($path)||filesize($path)>4096)throw new RuntimeException('Unsafe appearance config');
    $hash=hash_file('sha256',$path);if(!is_string($hash))throw new RuntimeException('Cannot read appearance revision');return $hash;
}
function hd_appearance_save(array $p,string $expected,string $dir=HD_APPEARANCE_DIR): void {
    $p=hd_appearance_validate($p);
    if(!preg_match('/\A[0-9a-f]{64}\z/D',$expected)||!is_dir($dir)||is_link($dir)||is_link($dir.'/appearance.lock'))throw new RuntimeException('Unsafe appearance directory');
    $lock=fopen($dir.'/appearance.lock','c');if(!$lock||!flock($lock,LOCK_EX))throw new RuntimeException('Appearance lock unavailable');
    $temp=null;
    try{
        if(!hash_equals(hd_appearance_revision($dir),$expected))throw new LogicException('Settings changed; reload before saving');
        $raw=json_encode($p,JSON_THROW_ON_ERROR|JSON_UNESCAPED_UNICODE)."\n";
        $temp=tempnam($dir,'.appearance-');if(!is_string($temp))throw new RuntimeException('Unable to stage appearance');
        $f=fopen($temp,'wb');if(!$f)throw new RuntimeException('Unable to open staged file');
        try{if(fwrite($f,$raw)!==strlen($raw)||!fflush($f)||!fsync($f))throw new RuntimeException('Unable to persist settings');}finally{fclose($f);}
        if(!chmod($temp,0644)||!rename($temp,$dir.'/site.json'))throw new RuntimeException('Unable to save appearance');
        $temp=null;
    }finally{if(is_string($temp)&&is_file($temp))unlink($temp);flock($lock,LOCK_UN);fclose($lock);}
}
function hd_appearance_css(array $p): string {
    $p=hd_appearance_validate($p);
    [$bg,$surface,$text,$accent]=HD_APPEARANCE_PALETTES[$p['theme']]??[$p['background'],$p['surface'],$p['text'],$p['accent']];
    $font=['system'=>'system-ui,sans-serif','serif'=>'Georgia,serif','mono'=>'ui-monospace,monospace'][$p['font']];
    $size=['normal'=>16,'large'=>18,'extra'=>20][$p['font_size']];
    $pad=['compact'=>12,'comfortable'=>20,'spacious'=>32][$p['density']];
    // The only CSS-interpolated values are validated six-digit colors and finite preset maps.
    return ":root{--bg:$bg;--panel:$surface;--panel2:$surface;--gold:$accent;--gold2:$accent;--text:$text;--muted:$text;--line:$accent;}\n".
        "body{background-color:$bg;color:$text;font-family:$font;font-size:{$size}px;} h1,h2,h3,.brand{font-family:$font;} a,nav a,.eyebrow{color:$accent;} .site-header,.site-footer,.card,.panel,.timeline-item{background-color:$surface;border-color:$accent;color:$text;} .card,.panel,.timeline-item{padding:{$pad}px;} input,select,textarea{background-color:$bg;color:$text;border-color:$accent;} a:focus-visible,button:focus-visible{outline:3px solid $accent;outline-offset:3px;}\n".
        "@media(max-width:650px){.card,.panel,.timeline-item{padding:min({$pad}px,16px)}}\n";
}
