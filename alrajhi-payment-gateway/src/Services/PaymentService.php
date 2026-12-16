<?php

namespace AlRajhi\Services;

use AlRajhi\Config;
use AlRajhi\Encryption\AesCrypt;
use AlRajhi\Exceptions\GatewayException;
use AlRajhi\Http\Requests\PaymentRequest;
use AlRajhi\Http\Transport;

/**
 * إنشاء طلب دفع — Bank Hosted أو Merchant Hosted.
 */
final class PaymentService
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
     * يبني حزمة trandata لدفع.
     *
     * @param array{amt:string,id:string,currency?:string,action?:string,udf1?:string,udf2?:string} $fields
     */
    public function build(PaymentRequest|array $fields): string
    {
        $req = $fields instanceof PaymentRequest ? $fields : PaymentRequest::fromArray($fields);
        $req->assertValid();

        $query = http_build_query([
            'id' => (string) $this->config->get('tranportal_id'),
            'password' => (string) $this->config->get('tranportal_password'),
            'action' => $req->action,
            'amt' => $req->amount,
            'currency' => $req->currency ?? (string) $this->config->get('merchant_currency', 'SAR'),
            'responseURL' => (string) $this->config->get('response_url'),
            'errorURL' => (string) $this->config->get('error_url'),
            'trackid' => $req->trackId,
            'udf1' => $req->reference,
            'type' => $this->config->get('payment_type') === 'merchant_hosted' ? '10' : '1',
        ], '', '&', PHP_QUERY_RFC1738);

        return $this->crypt->encryptQuery($query);
    }

    /** رابط تحويل المتصفح إلى البوابة (Bank Hosted). */
    public function redirectUrl(PaymentRequest|array $fields): string
    {
        $this->config->assertReady();
        return $this->config->bankHost() . 'servlets/tran.jsp?' . $this->build($fields);
    }

    /** يرسل طلب الدفع ويصله رد (Merchant Hosted / استعلام فوري). */
    public function send(PaymentRequest|array $fields): array
    {
        $this->config->assertReady();
        $body = $this->transport->post('servlets/tran.jsp', [
            'trandata' => $this->crypt->encrypt(
                http_build_query([
                    'id' => (string) $this->config->get('tranportal_id'),
                    'password' => (string) $this->config->get('tranportal_password'),
                    'action' => '1',
                    'amt' => $fields instanceof PaymentRequest ? $fields->amount : (string) ($fields['amt'] ?? ''),
                    'currency' => (string) $this->config->get('merchant_currency', 'SAR'),
                    'responseURL' => (string) $this->config->get('response_url'),
                    'errorURL' => (string) $this->config->get('error_url'),
                ])
            ),
            'aliasName' => (string) $this->config->get('alias_name'),
        ]);

        return GatewayException::fromResponse($this->transport->decode($body, $this->crypt), 'دفع');
    }
}
