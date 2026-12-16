<?php

namespace AlRajhi\Http;

use AlRajhi\Config;
use RuntimeException;

/**
 * ناقل HTTP بسيط إلى البوابة (cURL) — قابل للاستبدال في الاختبارات.
 */
final class Transport
{
    public function __construct(private Config $config)
    {
    }

    /**
     * @param string $endpoint مسار مثل "servlets/tran.jsp"
     * @param array<string,string> $form
     */
    public function post(string $endpoint, array $form): string
    {
        $url = $this->config->bankHost() . ltrim($endpoint, '/');
        $ch = curl_init($url);

        curl_setopt_array($ch, [
            CURLOPT_POST => true,
            CURLOPT_POSTFIELDS => http_build_query($form),
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_TIMEOUT => (int) $this->config->get('timeout', 30),
            CURLOPT_SSL_VERIFYPEER => (bool) $this->config->get('verify_ssl', true),
            CURLOPT_SSL_VERIFYHOST => (bool) $this->config->get('verify_ssl', true) ? 2 : 0,
            CURLOPT_HTTPHEADER => ['Content-Type: application/x-www-form-urlencoded'],
        ]);

        $body = curl_exec($ch);
        $error = curl_error($ch);
        $status = (int) curl_getinfo($ch, CURLINFO_RESPONSE_CODE);
        curl_close($ch);

        if ($body === false) {
            throw new RuntimeException("تعذّر الاتصال بالبوابة: {$error}");
        }
        if ($status >= 400) {
            throw new RuntimeException("البوابة ردّت بحالة HTTP {$status}.");
        }
        return (string) $body;
    }

    /** يفك جسم رد البوابة إلى مصفوفة (يعالج trandata المشفّرة). */
    public function decode(string $body, \AlRajhi\Encryption\AesCrypt $crypt): array
    {
        $parsed = [];
        parse_str($body, $parsed);

        $encrypted = $parsed['trandata'] ?? '';
        if (is_string($encrypted) && $encrypted !== '') {
            return $crypt->decryptToArray($encrypted);
        }
        return $parsed;
    }
}
