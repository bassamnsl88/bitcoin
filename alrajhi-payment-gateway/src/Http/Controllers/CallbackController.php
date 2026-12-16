<?php

namespace AlRajhi\Http\Controllers;

use AlRajhi\Config;
use AlRajhi\Encryption\AesCrypt;
use AlRajhi\Exceptions\GatewayException;

/**
 * استقبال ردود البنك على Response URL / Error URL.
 *
 * لا يثق بالمتصفح: يفك trandata بالمفتاح المشترك ويعيد مصفوفة موحّدة
 * لتقرّر طبقة التطبيق بعدها ما تفعله (تحديث الطلب، إرسال إيصال، …).
 */
final class CallbackController
{
    public function __construct(
        private Config $config,
        private ?AesCrypt $crypt = null
    ) {
        $this->crypt ??= new AesCrypt((string) $config->get('resource_key', ''));
    }

    /**
     * @param array<string,string> $input عادة $_POST أو $_GET
     * @return array{ok:bool,track_id:?string,trans_id:?string,amount:?string,status:?string,error_text:?string,raw:array}
     */
    public function handle(array $input): array
    {
        $trandata = (string) ($input['trandata'] ?? '');
        $empty = [
            'ok' => false, 'track_id' => null, 'trans_id' => null,
            'amount' => null, 'status' => null, 'error_text' => 'trandata مفقود',
            'raw' => [],
        ];

        if ($trandata === '') {
            return $empty;
        }

        try {
            $data = $this->crypt->decryptToArray($trandata);
        } catch (\Throwable $e) {
            $empty['error_text'] = 'تعذّر فك التشفير — قد يكون الرد مزوّرًا.';
            return $empty;
        }

        $ok = GatewayException::isSuccess($data);

        return [
            'ok' => $ok,
            'track_id' => $data['trackid'] ?? null,
            'trans_id' => $data['transid'] ?? null,
            'amount' => $data['amt'] ?? null,
            'status' => $data['status'] ?? null,
            'error_text' => $data['error_text'] ?? null,
            'raw' => $data,
        ];
    }

    /** رد HTML مختصر لصفحة العودة (بلا تسريب حقول السر). */
    public function renderPage(array $result): string
    {
        $title = $result['ok'] ? 'تمت العملية بنجاح' : 'لم تكتمل العملية';
        $id = htmlspecialchars((string) ($result['track_id'] ?? '—'), ENT_QUOTES, 'UTF-8');
        $msg = htmlspecialchars((string) ($result['error_text'] ?? ''), ENT_QUOTES, 'UTF-8');

        return "<!DOCTYPE html>\n<html lang=\"ar\" dir=\"rtl\"><head><meta charset=\"utf-8\">"
            . "<title>{$title}</title></head><body style=\"font-family:system-ui\">"
            . "<h1>{$title}</h1><p>رقم العملية: <code>{$id}</code></p>"
            . ($msg !== '' ? "<p>{$msg}</p>" : '')
            . "</body></html>";
    }
}
