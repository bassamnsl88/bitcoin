<?php

namespace AlRajhi\Http\Requests;

use InvalidArgumentException;

/**
 * طلب دفع مُتحقَّق منه قبل البناء.
 */
final class PaymentRequest
{
    public function __construct(
        public readonly string $amount,
        public readonly string $reference,
        public readonly string $action = '1',
        public readonly ?string $currency = null,
        public readonly string $trackId = ''
    ) {
    }

    public static function fromArray(array $fields): self
    {
        return new self(
            amount: (string) ($fields['amt'] ?? ''),
            reference: (string) ($fields['id'] ?? ''),
            action: (string) ($fields['action'] ?? '1'),
            currency: isset($fields['currency']) ? (string) $fields['currency'] : null,
            trackId: (string) ($fields['trackid'] ?? '')
        );
    }

    public function assertValid(): void
    {
        if (!preg_match('/^\d+(\.\d{1,3})?$/', $this->amount)) {
            throw new InvalidArgumentException('المبلغ غير صالح: يجب أن يكون رقمًا موجبًا بثلاث خانات عشرية على الأكثر.');
        }
        if ((float) $this->amount <= 0) {
            throw new InvalidArgumentException('المبلغ يجب أن يكون أكبر من صفر.');
        }
        if ($this->reference === '') {
            throw new InvalidArgumentException('معرّف العملية (id) مطلوب.');
        }
        if (!in_array($this->action, ['1', '2', '3', '4', '5'], true)) {
            throw new InvalidArgumentException('action غير معروف: 1 دفع · 2 استعلام بالمعرّف · 3 استرداد.');
        }
        if ($this->currency !== null && !preg_match('/^[A-Z]{3}$/', $this->currency)) {
            throw new InvalidArgumentException('العملة يجب أن تكون رمزًا من ثلاثة أحرف مثل SAR.');
        }
        if ($this->trackId !== '' && !preg_match('/^[A-Za-z0-9\-_.]{1,64}$/', $this->trackId)) {
            throw new InvalidArgumentException('معرّف التتبع يحتوي محروفًا غير مسموح.');
        }
    }

    /** معرّف تتبع مولَّد إن لم يُمرَّر один. */
    public function effectiveTrackId(): string
    {
        return $this->trackId !== '' ? $this->trackId : $this->reference;
    }
}
