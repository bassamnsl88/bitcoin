<?php

namespace AlRajhi\Services;

use AlRajhi\Config;
use AlRajhi\Encryption\AesCrypt;
use AlRajhi\Exceptions\GatewayException;
use AlRajhi\Http\Transport;

/**
 * الاستعلام عن حالة عملية — بالمعرّف أو بمعرّف التتبع، مع إمكانية التحقق من رد البنك.
 */
final class InquiryService
{
    public function __construct(
        private Config $config,
        private ?Transport $transport = null,
        private ?AesCrypt $crypt = null
    ) {
        $this->transport ??= new Transport($config);
        $this->crypt ??= new AesCrypt((string) $config->get('resource_key', ''));
    }

    /** استعلام: action=8 بالمعرّف، action=2 بمعرّف التتبع. */
    public function query(string $value, bool $byTrackId = true): array
    {
        $this->config->assertReady();

        $form = http_build_query([
            'id' => (string) $this->config->get('tranportal_id'),
            'password' => (string) $this->config->get('tranportal_password'),
            'action' => $byTrackId ? '2' : '8',
            'amt' => '0',
            'currency' => (string) $this->config->get('merchant_currency', 'SAR'),
            'trackid' => $byTrackId ? $value : '',
            'transid' => $byTrackId ? '' : $value,
        ]);

        $body = $this->transport->post('servlets/tran.jsp', [
            'trandata' => $this->crypt->encrypt($form),
            'aliasName' => (string) $this->config->get('alias_name'),
        ]);

        return $this->transport->decode($body, $this->crypt);
    }

    /** حالة نجاح؟ */
    public function isPaid(string $trackId): bool
    {
        $res = $this->query($trackId, true);
        return GatewayException::isSuccess($res) && ($res['status'] ?? '') === 'CAPTURED';
    }

    /**
     * يفك رد البنك على Return URL.
     *
     * @param string $trandata قيمة trandata المرسلة إلى responseURL
     */
    public function fromCallback(string $trandata): array
    {
        return GatewayException::fromResponse($this->crypt->decryptToArray($trandata), 'رد البنك');
    }
}
