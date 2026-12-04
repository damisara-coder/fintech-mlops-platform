import http from 'k6/http';
import { sleep, check } from 'k6';

export const options = {
  stages: [
    { duration: '10s', target: 10 },
    { duration: '10s', target: 25 },
    { duration: '10s', target: 5 },
  ],
  thresholds: {
    http_req_duration: ['p(95)<2000'],
  },
};

export default function () {
  const baseUrl = __ENV.TARGET_URL || 'http://host.docker.internal:8084';
  const res = http.get(`${baseUrl}/actuator/health`);
  check(res, {
    'status is 200 or 401 or 404': (r) => [200, 401, 404].includes(r.status),
  });
  sleep(0.2);
}
