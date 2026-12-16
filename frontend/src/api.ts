export async function responseError(response: Response): Promise<string> {
  if (response.status === 401) return 'Invalid credentials or session expired. Please sign in again.';
  const body = await response.json().catch(() => null);
  if (typeof body?.detail === 'string') return body.detail;
  if (Array.isArray(body?.detail)) {
    return body.detail.map((error: { loc?: (string | number)[]; msg?: string }) => {
      const field = error.loc?.filter(x => x !== 'body').join('.');
      return `${field ? field + ': ' : ''}${error.msg || 'Invalid value'}`;
    }).join('; ');
  }
  return `Request failed (${response.status}). Please try again.`;
}

export async function request<T>(path: string, token = '', data?: object, method = data ? 'POST' : 'GET'): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method,
    headers: { ...(data ? { 'Content-Type': 'application/json' } : {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: data ? JSON.stringify(data) : undefined,
    cache: 'no-store',
  });
  if (!response.ok) {
    if (response.status === 401 && token) window.dispatchEvent(new CustomEvent("eldermed:session-expired", { detail: token }));
    throw new Error(await responseError(response));
  }
  return await response.json() as T;
}
