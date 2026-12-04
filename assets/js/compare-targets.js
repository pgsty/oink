// Pure target discovery, axis selection, linked menu filtering and headings for Duo View.
(function (global) {
  'use strict';

  function normalizeItem(raw) {
    const item = raw && typeof raw === 'object' ? raw : {};
    return {
      ...item,
      code: typeof item.code === 'string' ? item.code : '',
      label: typeof item.label === 'string' ? item.label : '',
      direction: typeof item.direction === 'string' && item.direction ? item.direction : 'ltr',
      version: typeof item.version === 'string' ? item.version : '',
      latest: Boolean(item.latest),
    };
  }

  function langKey(item) {
    return item.code || item.label || '';
  }

  function sameLang(a, b) {
    if (!a || !b) return false;
    if (a.code && b.code) return a.code === b.code;
    return Boolean(a.label && b.label && a.label === b.label);
  }

  function createModel(rawCurrent, rawTargets) {
    const current = normalizeItem(rawCurrent);
    const targets = (Array.isArray(rawTargets) ? rawTargets : []).map(normalizeItem);
    const configuredOrder = Array.isArray(rawCurrent?.versions)
      ? rawCurrent.versions.filter(v => typeof v === 'string')
      : [];
    const seenVersions = [];
    const addVersion = v => {
      if (!seenVersions.includes(v)) seenVersions.push(v);
    };
    configuredOrder.forEach(v => {
      if (v === current.version || targets.some(t => t.version === v)) addVersion(v);
    });
    addVersion(current.version);
    targets.forEach(t => addVersion(t.version));

    const targetVersions = seenVersions.filter(v => targets.some(t => t.version === v));
    const seenLanguages = new Set([langKey(current)]);
    targets.forEach(t => seenLanguages.add(langKey(t)));

    const variesVersion = seenVersions.filter(Boolean).length > 1;
    const variesLanguage = seenLanguages.size > 1;
    const hasTranslation = targets.some(t => t.version === current.version);
    const hasVersion = targets.some(t => t.version !== current.version);

    return {
      current,
      targets,
      orderedVersions: seenVersions,
      targetVersions,
      variesVersion,
      variesLanguage,
      hasTranslation,
      hasVersion,
    };
  }

  function headingParts(item, model) {
    const parts = [];
    if (!item) return parts;
    if (item.label && (model.variesLanguage || !model.variesVersion || !item.version)) {
      parts.push({ text: item.label, lang: item.code, dir: item.direction });
    }
    if (item.version && (model.variesVersion || !item.label)) {
      parts.push({ text: item.version, dir: 'auto' });
    }
    return parts;
  }

  function formatHeading(item, model) {
    return headingParts(item, model).map(part => part.text).join(' · ');
  }

  function matchLanguageInPool(pool, wanted) {
    if (!wanted || !pool.length) return -1;
    const exact = pool.find(entry =>
      wanted.code && entry.target.code === wanted.code &&
      (!wanted.label || entry.target.label === wanted.label));
    if (exact) return exact.index;
    const byCode = wanted.code ? pool.find(entry => entry.target.code === wanted.code) : null;
    if (byCode) return byCode.index;
    const byLabel = wanted.label ? pool.find(entry => entry.target.label === wanted.label) : null;
    return byLabel ? byLabel.index : -1;
  }

  function languagesForVersion(model, version) {
    const v = typeof version === 'string' ? version : '';
    const list = [];
    model.targets.forEach((target, index) => {
      if (target.version === v) list.push({ target, index });
    });
    return list;
  }

  function selectVersionTarget(model, wantedVersion, preferredLang) {
    const pool = languagesForVersion(model, wantedVersion);
    if (!pool.length) return -1;
    if (preferredLang) {
      const hit = matchLanguageInPool(pool, preferredLang);
      if (hit >= 0) return hit;
    }
    const sameAsLeft = matchLanguageInPool(pool, model.current);
    if (sameAsLeft >= 0) return sameAsLeft;
    return pool[0].index;
  }

  function defaultOtherVersion(model, rememberedVersion) {
    const otherVersions = model.targetVersions.filter(v => v !== model.current.version);
    if (!otherVersions.length) return '';
    if (rememberedVersion && otherVersions.includes(rememberedVersion)) return rememberedVersion;
    if (!model.current.latest) {
      const latestVer = otherVersions.find(v =>
        model.targets.some(t => t.version === v && t.latest));
      if (latestVer) return latestVer;
    }
    const currentPos = model.orderedVersions.indexOf(model.current.version);
    if (currentPos >= 0) {
      const after = model.orderedVersions.slice(currentPos + 1).find(v => otherVersions.includes(v));
      if (after) return after;
    }
    return otherVersions[0];
  }

  function selectInitial(model, options = {}) {
    if (!model.targets.length) return -1;
    const saved = options.savedTarget;
    if (saved && typeof saved === 'object') {
      if (typeof saved.version === 'string' && saved.version) {
        const pool = languagesForVersion(model, saved.version);
        const hit = matchLanguageInPool(pool, saved);
        if (hit >= 0) return hit;
        if (pool.length) return pool[0].index;
      }
      const allPool = model.targets.map((target, index) => ({ target, index }));
      const legacyHit = matchLanguageInPool(allPool, saved);
      if (legacyHit >= 0) return legacyHit;
    }

    const preference = options.preference && typeof options.preference === 'object' ? options.preference : {};
    const reqAxis = options.axis;
    let axis;
    if (reqAxis === 'version' && model.hasVersion) axis = 'version';
    else if (reqAxis === 'translation' && model.hasTranslation) axis = 'translation';
    else axis = model.hasTranslation ? 'translation' : 'version';

    if (axis === 'translation' && model.hasTranslation) {
      const pool = languagesForVersion(model, model.current.version);
      const langPref = preference.language || preference.target;
      const hit = matchLanguageInPool(pool, langPref);
      return hit >= 0 ? hit : pool[0].index;
    }

    if (model.hasVersion) {
      const ver = defaultOtherVersion(model, preference.version);
      const hit = selectVersionTarget(model, ver, null);
      if (hit >= 0) return hit;
    }

    return 0;
  }

  function selectForVersion(model, version, currentRightTarget) {
    return selectVersionTarget(model, version, currentRightTarget);
  }

  function keyAction(model, currentRightTarget, key, shortcuts) {
    if (!key || typeof key !== 'string' || !currentRightTarget) return null;
    const lower = key.toLowerCase();
    const bKey = typeof shortcuts?.translation === 'string' ? shortcuts.translation.toLowerCase() : '';
    const vKey = typeof shortcuts?.version === 'string' ? shortcuts.version.toLowerCase() : '';
    if (lower !== bKey && lower !== vKey) return null;
    const diffVersion = model.variesVersion && currentRightTarget.version !== model.current.version;
    const diffLanguage = model.variesLanguage && !sameLang(currentRightTarget, model.current);
    if (lower === bKey && bKey) {
      if (!diffVersion || (diffVersion && diffLanguage) || !model.hasTranslation) {
        return { type: 'close' };
      }
      return { type: 'switch', axis: 'translation' };
    }
    if (lower === vKey && vKey) {
      if (diffVersion || !model.hasVersion) {
        return { type: 'close' };
      }
      return { type: 'switch', axis: 'version' };
    }
    return null;
  }

  const api = {
    createModel,
    formatHeading,
    headingParts,
    keyAction,
    languagesForVersion,
    selectForVersion,
    selectInitial,
  };
  global.OinkCompareTargets = api;
  if (typeof module === 'object' && module.exports) module.exports = api;
})(typeof window === 'object' ? window : globalThis);
