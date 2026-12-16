<?php

namespace AlRajhi;

use RuntimeException;

/**
 * حامل الإعدادات — يقرأ من ملف يعيد مصفوفة، ويحقّق الحقول الإلزامية.
 */
final class Config
{
    private function __construct(private array $values)
    {
    }

    public static function fromFile(string $path): self
    {
        if (!is_file($path)) {
            throw new RuntimeException("ملف الإعدادات غير موجود: {$path}");
        }
        $values = require $path;
        if (!is_array($values)) {
            throw new RuntimeException('ملف الإعدادات يجب أن يعيد مصفوفة.');
        }
        return new self($values);
    }

    public static function fromArray(array $values): self
    {
        return new self($values);
    }

    public function get(string $key, mixed $default = null): mixed
    {
        return $this->values[$key] ?? $default;
    }

    /** يتحقق من الحقول الإلزامية قبل أي اتصال بالبوابة. */
    public function assertReady(): void
    {
        foreach (['tranportal_id', 'tranportal_password', 'resource_key'] as $required) {
            if ((string) $this->get($required, '') === '') {
                throw new RuntimeException("إعداد ناقص: {$required} — املأه في .env");
            }
        }
        $mode = strtoupper((string) $this->get('mode', 'TEST'));
        if (!in_array($mode, ['TEST', 'PROD'], true)) {
            throw new RuntimeException("mode يجب أن يكون TEST أو PROD، والقيمة الحالية: {$mode}");
        }
    }

    public function isProduction(): bool
    {
        return strtoupper((string) $this->get('mode', 'TEST')) === 'PROD';
    }

    public function bankHost(): string
    {
        return rtrim((string) $this->get('bank_host', ''), '/') . '/';
    }
}
