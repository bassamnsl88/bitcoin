<?php
// فحص بنيوي بلا اعتماديات: يتحقق من صحة صياغة كل ملفات PHP واستيراد الصنف.
// التشغيل: php -S لاحقًا للتكامل الحقيقي — هذا الملف لا يتصل بالشبكة.

$root = __DIR__ . '/..';
$files = new RecursiveIteratorIterator(new RecursiveDirectoryIterator($root, FilesystemIterator::SKIP_DOTS));
$checked = 0;
$problems = [];

spl_autoload_register(function (string $class) use ($root): void {
    $prefix = 'AlRajhi\\';
    if (str_starts_with($class, $prefix)) {
        $path = $root . '/src/' . str_replace('\\', '/', substr($class, strlen($prefix))) . '.php';
        if (is_file($path)) {
            require $path;
        }
    }
});

foreach ($files as $file) {
    if ($file->getExtension() !== 'php') {
        continue;
    }
    $checked++;
    $out = [];
    $code = 0;
    exec('php -l ' . escapeshellarg($file->getPathname()) . ' 2>&1', $out, $code);
    if ($code !== 0) {
        $problems[] = $file->getPathname() . ': ' . implode(' ', $out);
    }
}

foreach (['AlRajhi\\Encryption\\AesCrypt', 'AlRajhi\\Config', 'AlRajhi\\Exceptions\\GatewayException'] as $class) {
    if (!class_exists($class)) {
        $problems[] = "تعذّر تحميل الصنف: {$class}";
    }
}

$crypt = new AlRajhi\Encryption\AesCrypt('0123456789abcdef0123456789abcdef');
$hex = $crypt->encrypt('amt=1.00');
if ($crypt->decrypt($hex) !== 'amt=1.00') {
    $problems[] = 'دورة التشفير/فك التشفير فشلت.';
}

echo "ملفات PHP مفحوصة: {$checked}\n";
echo "الأصناف: " . (class_exists('AlRajhi\\Services\\PaymentService') ? 'محملة' : 'ناقصة') . "\n";
echo $problems ? 'مشاكل:' . "\n- " . implode("\n- ", $problems) . "\n" : "لا مشاكل.\n";
exit($problems ? 1 : 0);
