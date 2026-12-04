const test = require('node:test');
const assert = require('node:assert/strict');
const {
  createModel,
  formatHeading,
  keyAction,
  languagesForVersion,
  selectForVersion,
  selectInitial,
} = require('../../assets/js/compare-targets.js');

test('single-version bilingual sites omit version headings and preserve legacy preferences', () => {
  const model = createModel(
    { url: '/docs/install/', code: 'en', label: 'English', version: 'v4.2', latest: true, versions: ['v4.2'] },
    [
      { url: '/zh/docs/install/', code: 'zh', label: '中文', version: 'v4.2', latest: true },
      { url: '/ja/docs/install/', code: 'ja', label: '日本語', version: 'v4.2', latest: true },
    ],
  );
  assert.equal(model.variesVersion, false);
  assert.equal(model.variesLanguage, true);
  assert.equal(model.hasTranslation, true);
  assert.equal(model.hasVersion, false);
  assert.equal(formatHeading(model.current, model), 'English');
  assert.equal(formatHeading(model.targets[0], model), '中文');
  assert.equal(
    selectInitial(model, { preference: { target: { code: 'ja', label: '日本語' } } }),
    1,
  );
});

test('monolingual versioned manuals omit language labels and choose default or next version', () => {
  const fromLatest = createModel(
    { url: '/docs/install/', code: 'en', label: 'English', version: 'v4.2', latest: true, versions: ['v4.2', 'v4.1', 'v3.2'] },
    [
      { url: '/v4.1/docs/install/', code: 'en', label: 'English', version: 'v4.1', latest: false },
      { url: '/v3.2/docs/install/', code: 'en', label: 'English', version: 'v3.2', latest: false },
    ],
  );
  assert.equal(fromLatest.variesVersion, true);
  assert.equal(fromLatest.variesLanguage, false);
  assert.equal(fromLatest.hasTranslation, false);
  assert.equal(fromLatest.hasVersion, true);
  assert.equal(formatHeading(fromLatest.current, fromLatest), 'v4.2');
  assert.equal(selectInitial(fromLatest, { axis: 'version' }), 0);

  const fromOlder = createModel(
    { url: '/v3.2/docs/install/', code: 'en', label: 'English', version: 'v3.2', latest: false, versions: ['v4.2', 'v4.1', 'v3.2'] },
    [
      { url: '/docs/install/', code: 'en', label: 'English', version: 'v4.2', latest: true },
      { url: '/v4.1/docs/install/', code: 'en', label: 'English', version: 'v4.1', latest: false },
    ],
  );
  assert.equal(selectInitial(fromOlder, { axis: 'version' }), 0, 'older version defaults to latest');
  assert.equal(
    selectInitial(fromOlder, { axis: 'version', preference: { version: 'v4.1' } }),
    1,
    'remembered version wins over default fallback',
  );
});

test('multilingual versioned matrix handles missing translations, linked menus and independent axis preferences', () => {
  const model = createModel(
    { url: '/zh/docs/install/', code: 'zh', label: '中文', version: 'v4.2', latest: true, versions: ['v4.2', 'v4.1', 'v3.2'] },
    [
      { url: '/docs/install/', code: 'en', label: 'English', version: 'v4.2', latest: true },
      { url: '/v4.1/docs/install/', code: 'en', label: 'English', version: 'v4.1', latest: false },
      { url: '/v3.2/docs/install/', code: 'en', label: 'English', version: 'v3.2', latest: false },
      { url: '/v3.2/zh/docs/install/', code: 'zh', label: '中文', version: 'v3.2', latest: false },
    ],
  );
  assert.equal(formatHeading(model.current, model), '中文 · v4.2');
  assert.equal(selectInitial(model, { axis: 'translation' }), 0, 'B opens v4.2 · English');
  assert.equal(
    selectInitial(model, { axis: 'version' }),
    1,
    'V opens v4.1 in its first available language when v4.1 · 中文 does not exist',
  );
  assert.equal(
    selectInitial(model, {
      axis: 'translation',
      preference: { version: 'v3.2', language: { code: 'en', label: 'English' } },
    }),
    0,
    'stored version preference never hijacks B',
  );
  assert.equal(
    selectInitial(model, {
      axis: 'version',
      preference: { version: 'v3.2', language: { code: 'en', label: 'English' } },
    }),
    3,
    'stored language preference never hijacks V away from current language',
  );
  assert.equal(languagesForVersion(model, 'v3.2').length, 2);
  assert.equal(
    selectForVersion(model, 'v3.2', model.targets[0]),
    2,
    'switching version preserves the right pane selected language when available',
  );
  assert.equal(
    selectForVersion(model, 'v4.1', model.targets[3]),
    1,
    'switching version falls back to first language when neither right nor left language exists',
  );
});

test('in-reader B and V close on active axis and retarget across axes', () => {
  const model = createModel(
    { url: '/zh/docs/install/', code: 'zh', label: '中文', version: 'v4.2', latest: true, versions: ['v4.2', 'v4.1'] },
    [
      { url: '/docs/install/', code: 'en', label: 'English', version: 'v4.2', latest: true },
      { url: '/v4.1/docs/install/', code: 'en', label: 'English', version: 'v4.1', latest: false },
      { url: '/v4.1/zh/docs/install/', code: 'zh', label: '中文', version: 'v4.1', latest: false },
    ],
  );
  const shortcuts = { translation: 'B', version: 'V' };
  // Viewing v4.2 · English (same version, other language)
  assert.deepEqual(keyAction(model, model.targets[0], 'b', shortcuts), { type: 'close' });
  assert.deepEqual(keyAction(model, model.targets[0], 'v', shortcuts), { type: 'switch', axis: 'version' });
  // Viewing v4.1 · 中文 (other version, same language)
  assert.deepEqual(keyAction(model, model.targets[2], 'v', shortcuts), { type: 'close' });
  assert.deepEqual(keyAction(model, model.targets[2], 'b', shortcuts), { type: 'switch', axis: 'translation' });
  // Viewing v4.1 · English (both axes differ -> either key closes)
  assert.deepEqual(keyAction(model, model.targets[1], 'b', shortcuts), { type: 'close' });
  assert.deepEqual(keyAction(model, model.targets[1], 'v', shortcuts), { type: 'close' });
});
