<?php
declare(strict_types=1);

function handle_area_workflow(
    array $user,
    string $method,
    string $csrf,
    string $privateRoot,
    string $dataRoot,
    string $nodeBinary = '/srv/hollowdeep-browser/node/bin/node'
): void {
    header('Content-Type: application/json; charset=utf-8');
    $error = static function (int $status, string $message): void {
        http_response_code($status);
        echo json_encode(['error' => $message], JSON_THROW_ON_ERROR);
    };

    if ($user['role'] !== 'admin') {
        $error(403, 'Administrator access is required.');
        return;
    }

    $request = null;
    if ($method === 'POST') {
        if (!hash_equals($csrf, $_SERVER['HTTP_X_HD_CSRF'] ?? '')) {
            $error(403, 'Refresh Area Studio and try again.');
            return;
        }
        if (strtolower(trim(explode(';', $_SERVER['CONTENT_TYPE'] ?? '')[0])) !== 'application/json') {
            $error(415, 'Send a JSON workflow request.');
            return;
        }
        $body = file_get_contents('php://input', false, null, 0, 600001);
        if ($body === false || strlen($body) > 600000) {
            $error(413, 'The workflow request is too large.');
            return;
        }
        try {
            $request = json_decode($body, false, 32, JSON_THROW_ON_ERROR);
            if (!is_object($request)) throw new JsonException('Expected a JSON object');
        } catch (JsonException) {
            $error(400, 'The workflow request is invalid.');
            return;
        }
    } elseif ($method !== 'GET') {
        header('Allow: GET, POST');
        $error(405, 'Use GET or POST for the workflow.');
        return;
    }

    $lock = null;
    $temp = null;
    try {
        if (is_link($dataRoot) || !is_dir($dataRoot)) throw new RuntimeException('Missing private workflow directory');
        $lock = fopen($dataRoot . '/kista.lock', 'c');
        if ($lock === false || !flock($lock, $method === 'POST' ? LOCK_EX : LOCK_SH)) {
            throw new RuntimeException('Workflow lock unavailable');
        }
        $file = $dataRoot . '/kista.json';
        $state = null;
        if (is_file($file)) {
            $state = json_decode(file_get_contents($file), false, 32, JSON_THROW_ON_ERROR);
            if (!is_object($state)) throw new RuntimeException('Invalid saved workflow');
        }
        $process = proc_open(
            [$nodeBinary, $privateRoot . '/workflow/area-workflow.mjs'],
            [0 => ['pipe', 'r'], 1 => ['pipe', 'w'], 2 => ['file', '/dev/null', 'a']],
            $pipes
        );
        if (!is_resource($process)) throw new RuntimeException('Workflow validator unavailable');
        try {
            $input = json_encode([
                'state' => $state, 'actor' => ['id' => (int) $user['id'], 'role' => $user['role']], 'request' => $request,
            ], JSON_THROW_ON_ERROR);
            if (fwrite($pipes[0], $input) !== strlen($input)) throw new RuntimeException('Incomplete workflow request');
            fclose($pipes[0]);
            unset($pipes[0]);
            $raw = stream_get_contents($pipes[1]);
        } finally {
            foreach ($pipes as $pipe) fclose($pipe);
            $status = proc_close($process);
        }
        if ($status !== 0 || $raw === false) throw new RuntimeException('Workflow validator failed');
        $result = json_decode($raw, false, 32, JSON_THROW_ON_ERROR);
        if (isset($result->error)) {
            $error($result->status, $result->error);
            return;
        }
        if (isset($result->state)) {
            $saved = json_encode($result->state, JSON_THROW_ON_ERROR);
            $temp = tempnam($dataRoot, 'write-');
            if ($temp === false || file_put_contents($temp, $saved) !== strlen($saved) || !rename($temp, $file)) {
                throw new RuntimeException('Could not save the workflow');
            }
            $temp = null;
        }
        echo json_encode(['workflow' => $result->view, 'csrf' => $csrf], JSON_THROW_ON_ERROR);
    } catch (Throwable $failure) {
        error_log('Area workflow: ' . $failure->getMessage());
        $error(503, 'Area Studio could not load or save the shared workflow.');
    } finally {
        if (is_string($temp) && is_file($temp)) unlink($temp);
        if (is_resource($lock)) fclose($lock);
    }
}
