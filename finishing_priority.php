<?php
// CLI-only adapter. Reuse the saved Scheduling model; no writes or migrations.
if (PHP_SAPI !== 'cli' || !in_array(count($argv),[2,3],true) || (count($argv)===3&&$argv[2]!=='--collection')) { http_response_code(404); exit(1); }
try {
    $root=realpath($argv[1]);
    if($root===false)throw new RuntimeException('Source missing');
    require $root.'/app/config.php';
    require_once $root.'/app/includes/excel-jobs.php';
    require_once $root.'/backend/controllers/LivePlanningController.php';
    $connection=db();
    $requested=count($argv)===3?json_decode(file_get_contents('php://stdin'),true,8,JSON_THROW_ON_ERROR):[];
    if(!is_array($requested)||count($requested)>50)throw new RuntimeException('Invalid requested work');
    foreach($requested as $wo)if(!is_string($wo)||!preg_match('/^60[0-9]{7}$/D',$wo))throw new RuntimeException('Invalid work order');
    $planning=new \FMPT\Repositories\PlanningRepository($connection);
    $source=new \FMPT\Repositories\ExcelJobRepository($connection);
    $decisions=new \FMPT\Repositories\PlannerDecisionRepository($connection);
    $model=$planning->snapshot(static function()use($planning,$source,$decisions,$requested):array{
        if(!$planning->available())return ['available'=>false,'top'=>[],'collectionJobs'=>[]];
        $settings=$planning->settings();$state=$source->state();$files=json_decode($state['source_metadata']??'[]',true,32,JSON_THROW_ON_ERROR);
        $complete=count(array_intersect(['02.Scan_WO_Moulding_2026.xlsx','03.Scan_WO_GRIND_2026.xlsx','05.Scan_WO_Pack_Online_2026.xlsx'],array_column($files,'file')))===3;
        $ranked=$complete?(new \FMPT\Services\WaitingPriorityService())->rank($planning->waiting(),$settings,new DateTimeImmutable('now')):['ranked'=>[],'review'=>[]];
        $ranked=(new \FMPT\Services\PlannerDecisionService())->apply($ranked,$decisions->available()?$decisions->all():[]);
        $eligible=[];$review=[];$held=[];
        foreach($ranked['ranked'] as $job)$eligible[$job['wo']]=$job;
        foreach($ranked['review'] as $job)$review[$job['wo']]=true;
        foreach($ranked['held'] as $job)$held[$job['wo']]=true;
        $jobs=[];
        foreach(array_unique($requested) as $wo){
            $record=$source->find($wo);$job=$record?json_decode($record['payload'],true,128,JSON_THROW_ON_ERROR):[];
            $status=$record&&(int)$record['present_in_source']===1?$record['source_status']:'missing';
            if($status==='waiting')$status=isset($held[$wo])?'held':(isset($eligible[$wo])?'waiting':'review');
            $lines=[];foreach($job['lines']??[] as $line)if(in_array($line,['COMEC OE','COMEC IAM'],true))$lines[]=substr($line,6);
            $jobs[]=['workOrder'=>$wo,'materialCode'=>$job['product_code']??null,'description'=>mb_substr((string)($job['product_name']??''),0,200),
                'state'=>$status,'planRank'=>$eligible[$wo]['position']??null,'recordedLines'=>array_values(array_unique($lines))];
        }
        return ['available'=>true,'complete'=>$complete,'settings'=>$settings,'top'=>array_slice($ranked['ranked'],0,3),'collectionJobs'=>$jobs,'sourceFiles'=>$files];
    });
    $health=excel_job_health();
    $priorities=[];
    foreach(array_slice($model['top']??[],0,3) as $job){
        $priorities[]=['rank'=>(int)$job['position'],'workOrder'=>(string)$job['wo'],
            'materialCode'=>(string)($job['product_code']??''),
            'description'=>mb_substr((string)($job['product_name']??''),0,200),
            'urgent'=>($job['planner']['state']??'normal')==='urgent'];
    }
    $checked=$health['last_checked_at']??null;
    echo json_encode(['available'=>($model['available']??false)===true,'complete'=>($model['complete']??false)===true,
        'health'=>$health['state'],'checkedAt'=>$checked?date(DATE_ATOM,strtotime($checked)):null,
        'generatedAt'=>gmdate(DATE_ATOM),'strategy'=>$model['settings']['strategy']??null,'priorities'=>$priorities,
        'collectionJobs'=>$model['collectionJobs']??[],'sourceFiles'=>$model['sourceFiles']??[]],JSON_THROW_ON_ERROR);
}catch(Throwable $error){fwrite(STDERR,"Scheduling feed unavailable\n");exit(1);}
