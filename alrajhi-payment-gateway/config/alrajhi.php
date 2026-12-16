<?php

/**
 * إعدادات الربط ببوابة الراجحي (Al Rajhi Bank — Neo / Tranportal).
 *
 * لا تكتب القيم السرية هنا. تُقرأ من متغيرات البيئة (انظر .env.example)
 * حتى لا تدخل المفاتيح في git.
 */
return [
    // معرّف بوابة التاجر الذي يمنحه البنك
    'tranportal_id' => getenv('ALRAJHI_TRANPORTAL_ID') ?: '',

    // كلمة مرور البوابة
    'tranportal_password' => getenv('ALRAJHI_TRANPORTAL_PASSWORD') ?: '',

    // مفتاح التشفير المتفق عليه لتشفير/فك تشفير trandata
    'resource_key' => getenv('ALRAJHI_RESOURCE_KEY') ?: '',

    // البوابة المصرفية
    'bank_host' => getenv('ALRAJHI_BANK_HOST') ?: 'https://securepay.alrajhibank.com.sa/',

    // TEST = بيئة التجربة (UAT) · PROD = الإنتاج
    'mode' => getenv('ALRAJHI_MODE') ?: 'TEST',

    // نوع الاستضافة: bank_hosted (تحويل المتصفح للبنك) أو merchant_hosted (حقول داخل موقعك)
    'payment_type' => getenv('ALRAJHI_PAYMENT_TYPE') ?: 'bank_hosted',

    // روابط العودة
    'response_url' => getenv('ALRAJHI_RESPONSE_URL') ?: 'https://example.test/payment/response',
    'error_url' => getenv('ALRAJHI_ERROR_URL') ?: 'https://example.test/payment/error',

    // بيانات التاجر كما تُعرض في كشف العميل
    'merchant_name' => getenv('ALRAJHI_MERCHANT_NAME') ?: 'Merchant',
    'merchant_currency' => getenv('ALRAJHI_MERCHANT_CURRENCY') ?: 'SAR',

    // اسم مورد واجهة الاستعلام/الاسترداد (نفسه في الغالب)
    'alias_name' => getenv('ALRAJHI_ALIAS_NAME') ?: 'alias',

    // مهلة الاتصال بالبوابة بالثواني
    'timeout' => (int) (getenv('ALRAJHI_TIMEOUT') ?: 30),

    // التحقق من شهادة TLS — لا تُطفئها في الإنتاج
    'verify_ssl' => filter_var(getenv('ALRAJHI_VERIFY_SSL') ?: 'true', FILTER_VALIDATE_BOOL),
];
