const DICT_URL = "/static/i18n/hi.json";
const TOKEN = /\{(\w+)\}/g;

// Replaces {name} tokens; a token without a parameter stays as written.
export function format(template, params = {}) {
  return template.replace(TOKEN, (token, name) =>
    Object.hasOwn(params, name) ? String(params[name]) : token,
  );
}

export async function loadDict(fetchImpl = (...args) => fetch(...args)) {
  const response = await fetchImpl(DICT_URL);
  if (!response.ok)
    throw new Error(`dictionary unavailable (${response.status})`);
  return response.json();
}

// An unknown key is returned as it is and reported, so a typo shows on screen and in the log.
export function createT(dict, onMissing = () => {}) {
  return (key, params) => {
    if (!Object.hasOwn(dict, key)) {
      onMissing(key);
      return key;
    }
    return format(dict[key], params);
  };
}
