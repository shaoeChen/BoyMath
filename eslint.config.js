// 前端 lint 設定。規則編號對應 docs/CODING_STANDARDS.md；選擇與理由見 docs/specs/0023-前端引入eslint.md。
const js = require('@eslint/js');
const globals = require('globals');

// 可能含 ^ 次方記法的欄位（規則 29）。新增這類欄位時要一併加進來。
const RICH_TEXT_FIELDS = 'problem_text|final_answer|answer|tip|key_move|ask|say|why|text';
const RICH_FIELD = `MemberExpression[property.name=/^(${RICH_TEXT_FIELDS})$/]`;
const RULE_29 =
  '規則 29：題目、答案、提示、破題句、思考問答可能含 ^ 次方，改用 renderRichText／appendRichText，答案用 renderMath。';
const RULE_30 = '規則 30：KaTeX 算式一律走 renderKatexMath（會先補指數大括號），不得直接呼叫 katex.render。';

module.exports = [
  { ignores: ['verify/**', 'prototypes/**', '.tmp/**'] },
  {
    files: ['app/static/**/*.js'],
    ...js.configs.recommended,
    languageOptions: {
      ecmaVersion: 2022,
      sourceType: 'script',
      globals: {
        ...globals.browser,
        katex: 'readonly',
      },
    },
    rules: {
      ...js.configs.recommended.rules,
      'no-restricted-syntax': [
        'error',
        {
          selector: 'AssignmentExpression > MemberExpression.left[property.name=/^on[a-z]+$/]',
          message: '規則 21：事件一律用 addEventListener，不得指定 on* 屬性。',
        },
        {
          selector:
            "CallExpression[callee.property.name='setAttribute'] > Literal.arguments:first-child[value=/^on[a-z]+$/i]",
          message: '規則 21：事件一律用 addEventListener，不得用 setAttribute 設定 on* 屬性。',
        },
        {
          selector: 'MemberExpression[property.name=/^(innerHTML|outerHTML)$/]',
          message: '規則 22：不得使用 innerHTML／outerHTML；文字用 textContent，結構用 createElement。',
        },
        {
          selector: "CallExpression[callee.property.name='insertAdjacentHTML']",
          message: '規則 22：不得使用 insertAdjacentHTML；改用 createElement 與 append。',
        },
        {
          selector: "CallExpression[callee.object.name='document'][callee.property.name=/^(write|writeln)$/]",
          message: '規則 22：不得使用 document.write。',
        },
        {
          selector: `AssignmentExpression[left.property.name='textContent'] > :not(MemberExpression.left) ${RICH_FIELD}, AssignmentExpression[left.property.name='textContent'] > ${RICH_FIELD}.right`,
          message: RULE_29,
        },
        {
          selector: `CallExpression[callee.property.name='createTextNode'] ${RICH_FIELD}`,
          message: RULE_29,
        },
        {
          selector: `CallExpression[callee.name='el'] > *.arguments:nth-child(3) ${RICH_FIELD}, CallExpression[callee.name='el'] > ${RICH_FIELD}.arguments:nth-child(3)`,
          message: RULE_29,
        },
        {
          selector:
            "CallExpression[callee.object.name='katex'][callee.property.name=/^(render|renderToString)$/]:not(:has(Property[key.name='throwOnError'][value.value=false]))",
          message: '規則 23：KaTeX 渲染一律帶 throwOnError: false。',
        },
        {
          selector:
            "CallExpression[callee.object.name='katex'][callee.property.name=/^(render|renderToString)$/]:not(:has(CallExpression[callee.name='braceExponents']))",
          message: RULE_30,
        },
      ],
    },
  },
  {
    files: ['app/static/figure.js'],
    languageOptions: {
      globals: {
        renderRichText: 'readonly',
      },
    },
  },
];
