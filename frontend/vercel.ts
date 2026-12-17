const backend = process.env.VERCEL_ENV === 'production'
  ? 'https://airline-system-3yo0.onrender.com'
  : 'https://airline-system-staging-verify.onrender.com'

export const config = {
  rewrites: [
    { source: '/api/:path*', destination: `${backend}/:path*` },
    { source: '/(.*)', destination: '/index.html' },
  ],
  headers: [
    { source: '/(.*)', headers: [
      { key: 'Referrer-Policy', value: 'no-referrer' },
      { key: 'X-Content-Type-Options', value: 'nosniff' },
    ] },
  ],
}
