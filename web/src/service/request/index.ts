import type { AxiosResponse } from 'axios';
import { BACKEND_ERROR_CODE, createFlatRequest } from '@sa/axios';
import { getServiceBaseURL } from '@/utils/service';
import { localStg } from '@/utils/storage';
import { showErrorMsg } from './shared';
import type { RequestInstanceState } from './type';

const isHttpProxy = import.meta.env.DEV && import.meta.env.VITE_HTTP_PROXY === 'Y';
const { baseURL } = getServiceBaseURL(import.meta.env, isHttpProxy);

/**
 * The algo service answers with a unified envelope `{ code, msg, data }`, where
 * `code === 200` means success. `/healthz` is the only exception: it returns a
 * bare object, so a response without a numeric `code` is passed through as-is.
 */
function isEnvelope(body: unknown): body is App.Service.Response<unknown> {
  return Boolean(body) && typeof body === 'object' && typeof (body as { code?: unknown }).code === 'number';
}

export const request = createFlatRequest(
  {
    baseURL,
    // video upload + inference can take minutes; single requests are capped by
    // the service itself (30s) and by a per-call timeout where it matters
    timeout: 10 * 60 * 1000
  },
  {
    defaultState: {
      errMsgStack: [],
      refreshTokenPromise: null
    } as RequestInstanceState,
    transform(response: AxiosResponse<App.Service.Response<any>>) {
      const body = response.data;

      if (!isEnvelope(body)) {
        return body;
      }

      return body.data;
    },
    async onRequest(config) {
      // the algo service only checks the token when API_KEY is configured;
      // the value is editable on the settings page
      const apiKey = localStg.get('apiKey');
      if (apiKey) {
        Object.assign(config.headers, { Authorization: `Bearer ${apiKey}` });
      }

      // let the browser set the multipart boundary for video uploads
      if (config.data instanceof FormData) {
        config.headers.delete('Content-Type');
      }

      return config;
    },
    isBackendSuccess(response) {
      const body = response.data;

      if (!isEnvelope(body)) {
        return true;
      }

      return String(body.code) === import.meta.env.VITE_SERVICE_SUCCESS_CODE;
    },
    async onBackendFail() {
      // the algo service has no login / token refresh flow, so there is
      // nothing to retry here; the error is surfaced by `onError`
      return null;
    },
    onError(error) {
      // background probes (e.g. the health check) handle their own state in the
      // UI, so they must not raise a toast on every poll
      const silentError = (error.config as { silentError?: boolean } | undefined)?.silentError;

      if (silentError) {
        return;
      }

      let message = error.message;
      let backendErrorCode = '';

      if (error.code === BACKEND_ERROR_CODE) {
        message = error.response?.data?.msg || message;
        backendErrorCode = String(error.response?.data?.code || '');
      }

      // the service reports its own failures with a Chinese `msg`; keep it
      if (backendErrorCode === 'ECONNABORTED' || error.code === 'ECONNABORTED') {
        message = '请求超时，请稍后重试或改用批量接口';
      }

      showErrorMsg(request.state, message);
    }
  }
);
