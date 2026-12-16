<?php

namespace AlRajhi\Encryption;

use RuntimeException;

/**
 * تشفير وفك تشفير حزم trandata.
 *
 * البوابة تتفق مع التاجر على مفتاح (resource key) يُختزل إلى 32 بايت،
 * ويُشفَّر النص بـ AES-128-CBC (PHP يختار المفتاح حسب طوله، فيكون AES-256-CBC
 * عندما يكون المفتاح 32 بايت). الناتج يُرمَّز hex.
 */
final class AesCrypt
{
    private string $key;
    private string $iv;
    private string $cipher;

    public function __construct(string $resourceKey, ?string $iv = null, string $cipher = 'AES-256-CBC')
    {
        if ($resourceKey === '') {
            throw new RuntimeException('مفتاح التشفير (resource key) مطلوب.');
        }

        // المفتاح: 32 بايت بالضبط
        $this->key = substr(sprintf('%-32s', $resourceKey), 0, 32);

        // المتجه الابتدائي: 16 بايت — بادئة ثابتة ثم أصفار
        $this->iv = substr(str_pad($iv ?? 'PGKEYENCDECIVSHD', 16, '0'), 0, 16);

        if (!in_array($cipher, openssl_get_cipher_methods(), true)) {
            throw new RuntimeException("التشفير {$cipher} غير متوفر في هذا الإصدار من PHP.");
        }
        $this->cipher = $cipher;
    }

    /** يشفّر نصًا ويعيد hex (شكل trandata المطلوب في البوابة). */
    public function encrypt(string $plain): string
    {
        $raw = openssl_encrypt($plain, $this->cipher, $this->key, OPENSSL_RAW_DATA, $this->iv);
        if ($raw === false) {
            throw new RuntimeException('فشل التشفير.');
        }
        return bin2hex($raw);
    }

    /** يفك تشفير hex قادم من البوابة. */
    public function decrypt(string $hex): string
    {
        $data = @hex2bin(trim($hex));
        if ($data === false || $data === '') {
            throw new RuntimeException('trandata ليس hex صالحًا.');
        }
        $plain = openssl_decrypt($data, $this->cipher, $this->key, OPENSSL_RAW_DATA, $this->iv);
        if ($plain === false) {
            throw new RuntimeException('فشل فك التشفير: المفتاح أو المتجه الابتدائي غير مطابق.');
        }
        return $plain;
    }

    /** يحوّل نص استعلام إلى trandata. */
    public function encryptQuery(string $query = ''): string
    {
        return 'trandata=' . rawurlencode($this->encrypt($query));
    }

    /** يفك trandata ويعيده كاملًا بما فيه المحرّرون (success=...&...). */
    public function decryptTrandata(string $trandata): string
    {
        return $this->decrypt($trandata);
    }

    /** يفك trandata إلى مصفوفة مفاتيح/قيم. */
    public function decryptToArray(string $trandata): array
    {
        $out = [];
        parse_str($this->decryptTrandata($trandata), $out);
        return $out;
    }
}
