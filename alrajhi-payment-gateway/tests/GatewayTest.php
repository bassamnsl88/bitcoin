<?php

namespace AlRajhi\Tests;

use AlRajhi\Config;
use AlRajhi\Encryption\AesCrypt;
use AlRajhi\Exceptions\GatewayException;
use AlRajhi\Http\Controllers\CallbackController;
use AlRajhi\Http\Requests\PaymentRequest;
use AlRajhi\Services\RefundService;
use PHPUnit\Framework\TestCase;

/**
 * اختبارات بيئة التجربة (UAT / Sandbox) — بلا شبكة.
 */
final class GatewayTest extends TestCase
{
    private function config(): Config
    {
        return Config::fromArray([
            'tranportal_id' => 'test-id',
            'tranportal_password' => 'test-password',
            'resource_key' => '0123456789abcdef0123456789abcdef',
            'bank_host' => 'https://securepay.example.test/',
            'mode' => 'TEST',
            'payment_type' => 'bank_hosted',
            'response_url' => 'https://merchant.example.test/response',
            'error_url' => 'https://merchant.example.test/error',
            'merchant_currency' => 'SAR',
            'verify_ssl' => false,
        ]);
    }

    public function testEncryptRoundTrip(): void
    {
        $crypt = new AesCrypt('0123456789abcdef0123456789abcdef');
        $plain = 'id=test-id&amt=10.50&trackid=INV-1';
        $hex = $crypt->encrypt($plain);

        $this->assertNotSame($plain, $hex);
        $this->assertMatchesRegularExpression('/^[0-9a-f]+$/', $hex);
        $this->assertSame($plain, $crypt->decrypt($hex));
        $this->assertSame(['id' => 'test-id', 'amt' => '10.50', 'trackid' => 'INV-1'],
            $crypt->decryptToArray($hex));
    }

    public function testWrongKeyFails(): void
    {
        $this->expectException(\RuntimeException::class);
        $hex = (new AesCrypt('key-one'))->encrypt('secret=1');
        (new AesCrypt('key-two-different'))->decrypt($hex);
    }

    public function testPaymentRedirectContainsTrandata(): void
    {
        $payment = new \AlRajhi\Services\PaymentService($this->config());
        $url = $payment->redirectUrl(['amt' => '10.50', 'id' => 'INV-1', 'action' => '1']);

        $this->assertStringStartsWith('https://securepay.example.test/servlets/tran.jsp?', $url);
        $this->assertStringContainsString('trandata=', $url);
    }

    public function testInvalidAmountRejected(): void
    {
        $this->expectException(\InvalidArgumentException::class);
        PaymentRequest::fromArray(['amt' => '-5', 'id' => 'INV-2'])->assertValid();
    }

    public function testRefundRejectsBadAmount(): void
    {
        $this->expectException(\InvalidArgumentException::class);
        (new RefundService($this->config()))->refund('T-1', '1.0000', 'R-1');
    }

    public function testCallbackDecryptsAndFlagsSuccess(): void
    {
        $crypt = new AesCrypt('0123456789abcdef0123456789abcdef');
        $payload = $crypt->encrypt('result=0&trackid=INV-1&transid=77&amt=10.50&status=CAPTURED');

        $res = (new CallbackController($this->config(), $crypt))->handle(['trandata' => $payload]);

        $this->assertTrue($res['ok']);
        $this->assertSame('INV-1', $res['track_id']);
        $this->assertSame('CAPTURED', $res['status']);
    }

    public function testCallbackRejectsGarbage(): void
    {
        $res = (new CallbackController($this->config()))->handle(['trandata' => 'zzzz']);
        $this->assertFalse($res['ok']);
        $this->assertNotNull($res['error_text']);
    }

    public function testGatewayExceptionMapsCodes(): void
    {
        $e = new GatewayException('1', 'cancelled', []);
        $this->assertStringContainsString('أُلغيت', $e->getMessage());
        $this->assertFalse(GatewayException::isSuccess(['result' => '1']));
        $this->assertTrue(GatewayException::isSuccess(['result' => '0']));
    }

    public function testConfigAssertReady(): void
    {
        $this->expectException(\RuntimeException::class);
        Config::fromArray(['tranportal_id' => 'x'])->assertReady();
    }
}
