import { check } from 'k6';
// Load smoke test (k6): a signed-in user reading their profile, the path every request takes
// (token check, user lookup, serialisation). Same contract in base-nest and base-python.
// Run against a production build: `mise run load` (BASE_URL defaults to http://localhost:3000).
import http from 'k6/http';

const BASE = `${__ENV.BASE_URL || 'http://localhost:3000'}/api/v1`;
const JSON_HEADERS = { 'Content-Type': 'application/json' };

export const options = {
  scenarios: { steady: { executor: 'constant-vus', vus: 20, duration: '30s' } },
  thresholds: {
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<200'],
  },
};

export function setup() {
  const body = JSON.stringify({
    email: `load-${Date.now()}@example.com`,
    fullName: 'Load Test',
    password: 'load-test-password',
  });
  const res = http.post(`${BASE}/auth/register`, body, { headers: JSON_HEADERS });
  check(res, { registered: (r) => r.status === 201 });
  return { token: res.json('accessToken') };
}

export default function ({ token }) {
  const res = http.get(`${BASE}/users/me`, { headers: { Authorization: `Bearer ${token}` } });
  check(res, { 'profile 200': (r) => r.status === 200 });
}
