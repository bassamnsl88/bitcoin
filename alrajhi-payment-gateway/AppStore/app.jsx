import React from 'react';

const FIGMA = 'https://www.figma.com/file/ALRAJHI-APP-STORE';

const data = {
  name: 'alrajhi bank',
  subtitle: 'Al Rajhi Banking and Investment Corporation · خدمات مالية · مجانًا',
  version: '7.8.4',
  rating: '٤٫٧',
  ratings: '٣٫٦ مليون من التقييمات',
  size: '254.6 MB',
  minOs: 'iOS 15.0',
  privacy: 'بيانات تشخيص أخرى — تحليلات · تخصيص المنتج · وظيفة التطبيق',
};

const Artboard = () => (
  <article style={{ width: 1024, height: 500, background: '#fff', border: '1px solid #e5e5e7', borderRadius: 20, padding: 48, display: 'flex', gap: 40, alignItems: 'center', boxShadow: '0 10px 40px rgba(0,0,0,.08)', flex: '0 0 auto' }}>
    <img src="AppStore/assets/icon.png" alt="app icon" width="220" height="220" style={{ borderRadius: 48, boxShadow: '0 10px 30px rgba(0,0,0,.18)', objectFit: 'cover' }} />
    <div style={{ fontFamily: '-apple-system, SF Arabic, system-ui', direction: 'ltr', textAlign: 'left' }}>
      <h1 style={{ fontSize: 64, margin: 0, letterSpacing: -1.5 }}>{data.name}</h1>
      <p style={{ fontSize: 24, color: '#6e6e73', margin: '10px 0 0' }}>Finance · Free</p>
      <p style={{ fontSize: 22, color: '#0066cc', margin: '18px 0 0' }}>Version {data.version}</p>
      <div style={{ display: 'flex', gap: 18, marginTop: 26, flexDirection: 'row' }}>
        <a href={FIGMA} target="_blank" rel="noreferrer" style={{ padding: '12px 26px', borderRadius: 99, background: '#0066cc', color: '#fff', fontSize: 18, textDecoration: 'none' }}>Open Figma</a>
        <a href="https://apps.apple.com/sa/app/alrajhi-bank/id1472508112?l=ar" target="_blank" rel="noreferrer" style={{ padding: '12px 26px', borderRadius: 99, border: '1px solid #c7c7cc', color: '#1d1d1f', fontSize: 18, textDecoration: 'none' }}>App Store</a>
      </div>
    </div>
  </article>
);

export function App() {
  return (
    <div style={{ background: '#fbf8f0', minHeight: '100vh', padding: 32, fontFamily: '-apple-system, SF Arabic, system-ui' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginBottom: 20, direction: 'rtl', fontWeight: 700 }}>
        <span>الدولة: السعودية · اللغة: العربية</span>
        <a href={FIGMA} target="_blank" rel="noreferrer" style={{ color: '#0066cc', textDecoration: 'none' }}>زيارة الموقع الرسمي</a>
      </div>
      <Artboard />
      <p style={{ direction: 'rtl', color: '#6b7c73', fontSize: 13, marginTop: 14 }}>
        {data.name} · {data.version} · {data.rating} من ٥ ({data.ratings}) · {data.size} · {data.minOs}
      </p>
      <p style={{ direction: 'rtl', color: '#6b7c73', fontSize: 13 }}>الخصوصية: {data.privacy}</p>
      <p style={{ direction: 'rtl', color: '#6b7c73', fontSize: 13 }}>{data.subtitle}</p>
    </div>
  );
}
