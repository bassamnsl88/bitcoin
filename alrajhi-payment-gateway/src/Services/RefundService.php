<?php

namespace AlRajhi\Services;

use AlRajhi\Config;
use AlRajhi\Encryption\AesCrypt;
use AlRajhi\Exceptions\GatewayException;
use AlRajhi\Http\Transport;

/**
 * استرداد مبلغ — كلي أو جزئي — بسدّاد المعرّف الأصلي.
 */
final class RefundService
{
    public function __construct(
        private Config $config,
        private ?Transport $transport = null,
        private ?AesCrypt $crypt = null
    ) {
        $this->transport ??= new Transport($config);
        $this->crypt ??= new AesCrypt((string) $config->get('resource_key', ''));
    }

    /**
     * @param string $transId معرّف العملية كما أعاده البنك
     * @param string $amount المبلغ المطلوب استرداده (نفس عملة العملية الأصلية)
     * @param string $trackId معرّف تتبع فريد للاسترداد
     */
    public function refund(string $transId, string $amount, string $trackId): array
    {
        $this->config->assertReady();

        if (!preg_match('/^\d+(\.\d{1,3})?$/', $amount)) {
            throw new \InvalidArgumentException('المبلغ يجب أن يكون رقمًا بثلاث خانات عشرية على الأكثر.');
        }
        if ($transId === '' || $trackId === '') {
            throw new \InvalidArgumentException('المعرّف ومعرّف التتبع مطلوبان.');
        }

        $form = http_build_query([
            'id' => (string) $this->config->get('tranportal_id'),
            'password' => (string) $this->config->get('tranportal_password'),
            'action' => '3',
            'amt' => $amount,
            'currency' => (string) $this->config->get('merchant_currency', 'SAR'),
            'transid' => $transId,
            'trackid' => $trackId,
        ]);

        $body = $this->transport->post('servlets/tran.jsp', [
            'trandata' => $this->crypt->encrypt($form),
            'aliasName' => (string) $this->config->get('alias_name'),
        ]);

        return GatewayException::fromResponse($this->transport->decode($body, $this->crypt), 'استرداد');
    }
}
