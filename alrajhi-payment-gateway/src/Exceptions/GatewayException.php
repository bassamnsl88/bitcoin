<?php

namespace AlRajhi\Exceptions;

use RuntimeException;

/**
 * خطأ عائد من بوابة الراجحي.
 *
 * يحمل رمز الخطأ والرسالة كما وصلا، إضافة إلى ترجمة عربية للرموز الشائعة.
 */
class GatewayException extends RuntimeException
{
    /** ترجمة أكواد البوابة الشائعة إلى العربية. */
    private const MESSAGES = [
        '0' => 'تمت العملية بنجاح.',
        '1' => 'أُلغيت العملية من العميل.',
        '2' => 'انتهت مهلة العملية.',
        '3' => 'فشل التحقق من بصمة الحزمة — تأكد من المفتاح والكلمة السرية.',
        '4' => 'الحزمة تحمل خطأ غير مسمّى.',
        '5' => 'فشل التحقق من الحزمة أو رفضها.',
        '6' => 'تعارض في الحزمة الواردة.',
        '7' => 'رفض بنك العميل العملية.',
        '8' => 'المبلغ أكبر من الحد المسموح.',
        '9' => 'البيانات ناقصة في الطلب.',
    ];

    public function __construct(
        public readonly string $gatewayCode,
        public readonly string $gatewayMessage,
        public readonly array $payload = [],
        ?string $context = null
    ) {
        $ar = self::MESSAGES[$gatewayCode] ?? 'خطأ من بوابة الدفع.';
        parent::__construct(
            "بوابة الراجحي: [{$gatewayCode}] {$ar}" . ($context ? " — {$context}" : '')
            . ($gatewayMessage !== '' ? " ({$gatewayMessage})" : ''),
            0
        );
    }

    /** رسالة آمنة للعرض للمستخدم النهائي. */
    public function userMessage(): string
    {
        return self::MESSAGES[$this->gatewayCode] ?? 'تعذّر إتمام العملية، حاول لاحقًا.';
    }

    /** أي رمز غير 0 يُعد فشلًا. */
    public static function isSuccess(?array $response): bool
    {
        return ($response['result'] ?? null) === '0';
    }

    /** يُنشئ استثناءً من رد البوابة إن كان فاشلًا، وإلا يعيد الرد. */
    public static function fromResponse(array $response, string $context = ''): array
    {
        if (self::isSuccess($response)) {
            return $response;
        }
        throw new self(
            (string) ($response['result'] ?? '-'),
            (string) ($response['error_text'] ?? $response['error'] ?? ''),
            $response,
            $context
        );
    }
}
