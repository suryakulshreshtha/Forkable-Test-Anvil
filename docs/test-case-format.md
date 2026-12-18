# 🧪 Test case format reference

A test case is a list of **steps**. Each step is a small JSON object. The same format is used by the generator, the editor, the engine, Jira/Azure DevOps push and the pytest export, so what you approve is exactly what runs.

```json
[
  {"action": "goto", "url": "/login"},
  {"action": "fill", "target": {"by": "label", "value": "Username"}, "value": "{{data.username}}"},
  {"action": "click", "target": {"by": "role", "role": "button", "name": "Sign in"}},
  {"action": "assert", "check": "visible", "target": {"by": "role", "role": "heading", "name": "Products"}}
]
```

---

## 🎬 Actions

| Action | Needs | Example | What it does |
|---|---|---|---|
| `goto` | `url` | `{"action": "goto", "url": "/login"}` | Opens a page. Relative URLs are joined to the plan's target URL. Records the page's HTTP status for later checks. |
| `click` | `target` | `{"action": "click", "target": {...}}` | Clicks an element |
| `dblclick` | `target` | | Double-clicks |
| `fill` | `target`, `value` | `{"action": "fill", "target": {...}, "value": "hello"}` | Clears a field and types the value |
| `clear` | `target` | | Empties a field |
| `select` | `target`, `value` | `{"action": "select", "target": {...}, "value": "UK"}` | Chooses an option in a drop-down |
| `check` / `uncheck` | `target` | | Ticks or unticks a checkbox |
| `press` | `target`, `value` | `{"action": "press", "target": {...}, "value": "Enter"}` | Presses a key in an element |
| `hover` | `target` | | Moves the mouse over an element |
| `wait_for` | `target`, optional `state` | `{"action": "wait_for", "target": {...}, "state": "hidden"}` | Waits until an element is `visible` (default), `hidden`, `attached` or `detached`. **Never** a fixed time. |
| `set_viewport` | `width`, `height` | `{"action": "set_viewport", "width": 375, "height": 667}` | Resizes the page (200–4000 px) |
| `throttle` | `profile` | `{"action": "throttle", "profile": "slow"}` | Network speed: `slow`, `offline` or `none` (Chromium only) |
| `assert` | `check` (+ more) | see below | A real check that passes or fails |
| `manual` | `text` | `{"action": "manual", "text": "Compare with the PDF invoice"}` | A step only a person can do. The case runs from the manual runner only. |

### Network profiles

| Profile | Latency | Download | Upload |
|---|---|---|---|
| `slow` | 400 ms | 50 000 bytes/s | 50 000 bytes/s |
| `offline` | — | none | none |
| `none` | normal | normal | normal |

These are Anvil's own presets, applied through the Chrome DevTools Protocol.

## 🎯 Targets — how elements are found

Targets are structured, so the engine never guesses an element from a sentence. Prefer them in this order:

| `by` | Fields | Example | Finds |
|---|---|---|---|
| `role` ⭐ | `role`, optional `name` | `{"by": "role", "role": "button", "name": "Sign in"}` | An element by its accessible role and name — what screen readers announce |
| `label` ⭐ | `value` | `{"by": "label", "value": "Email"}` | A form field by its label |
| `placeholder` | `value` | `{"by": "placeholder", "value": "Search"}` | A field by its placeholder |
| `text` | `value` | `{"by": "text", "value": "Free delivery"}` | An element by its visible text |
| `alt` | `value` | `{"by": "alt", "value": "Company logo"}` | An image by its alt text |
| `title` | `value` | `{"by": "title", "value": "Close"}` | An element by its title attribute |
| `test_id` | `value` | `{"by": "test_id", "value": "cart-total"}` | `data-testid="cart-total"` |
| `css` ⚠️ | `value` | `{"by": "css", "value": "#cart .total"}` | A CSS selector (allowed, but warned about: it breaks easily) |

Optional on every target:

| Field | Example | Meaning |
|---|---|---|
| `exact` | `"exact": true` | Match the name/text exactly instead of "contains" |
| `nth` | `"nth": 0` | Take the first (0), second (1)… match when several are expected |

Common roles: `button`, `link`, `heading`, `textbox`, `checkbox`, `radio`, `combobox`, `listitem`, `alert`, `dialog`, `main`, `navigation`, `img`, `table`, `row`, `cell`, `tab`.

> 🔍 If a target matches **more than one** element, the step fails with *"More than one element matches…"*. Make it more specific instead of hoping the first one is right.

## ✅ Checks (`"action": "assert"`)

| `check` | Needs | Example | Passes when |
|---|---|---|---|
| `status_equals` | `expected` (number) | `{"action": "assert", "check": "status_equals", "expected": 404}` | The last page load returned exactly this HTTP status |
| `status_in` | `expected` (list) | `"expected": [200, 304]` | The status is one of these |
| `url_contains` | `expected` | `"expected": "/products"` | The address contains the text |
| `url_starts_with` | `expected` | `"expected": "https://"` | The address starts with the text |
| `url_matches` | `expected` (regex) | `"expected": "/orders/\\d+$"` | The address matches the regular expression |
| `is_https` | — | | The address starts with `https://` |
| `title_contains` | `expected` | `"expected": "Checkout"` | The tab title contains the text |
| `title_matches` | `expected` (regex) | `"expected": "\\S"` | The title matches (here: is not empty) |
| `visible` / `hidden` | `target` | | The element is visible / hidden |
| `enabled` / `disabled` | `target` | | The element is enabled / disabled |
| `text_contains` | `target`, `expected` | `"expected": "Out of stock"` | The element's text contains the value |
| `text_equals` | `target`, `expected` | | The element's text is exactly the value |
| `value_equals` | `target`, `expected` | | A field's value is exactly the value |
| `count_equals` | `target`, `expected` (number) | `"expected": 3` | Exactly this many elements match |
| `no_console_errors` | — | | No `console.error` or uncaught JavaScript error so far |
| `no_horizontal_scroll` | — | | The page is not wider than the window |
| `load_time_under_ms` | `expected` (number) | `"expected": 3000` | The last `goto` finished faster than this |

Checks wait for their condition up to `ANVIL_ASSERT_TIMEOUT_MS` (default 5 s), so pages that render a bit late do not fail randomly — and no fixed sleeps are needed.

## 🔑 Test data placeholders

| Placeholder | Replaced with |
|---|---|
| `{{data.username}}` | The plan's test data value for key `username` |
| `{{base_url}}` | The plan's target URL |

Every `{{data.key}}` must be declared in the case's **data requirements**:

```json
[{"key": "username", "secret": false, "description": "A valid test account"},
 {"key": "password", "secret": true,  "description": "Its password"}]
```

Secret values are encrypted, masked as `••••` in every log and report, and (by default) never recorded in traces.

## 🧹 Quality rules

| Code | Severity | Rule | Why |
|---|---|---|---|
| `L000` | ❌ error | Steps must follow this format | A sentence is not a locator |
| `L001` | ❌ error | At least one `assert` step | A case without checks can only ever pass |
| `L003` | ❌ error | No fixed waits (`sleep`, `wait_ms`, `timeout_ms`) | Fixed waits are slow and still flaky |
| `L004` | ❌ error | Every `{{data.x}}` is declared | Missing data must block, not fail |
| `L005` | ⚠️ warning | Manual steps make the case manual-only | So it is never "passed" by a script |
| `L006` | ❌ error | Expected result is written | People must agree what "correct" is |
| `L007` | ❌ error | A status check needs a `goto` before it | The status belongs to a page load |
| `L008` | ❌ error | Negative tests check the specific error | No blanket "expect any error" logic |
| `L009` | ⚠️ warning | Prefer role/label/placeholder over CSS | CSS selectors break on redesigns |
| `L010` | ⚠️ warning | End with a check | The case should finish by proving its result |

Errors block approval. Warnings are shown but allowed.

## 📚 More examples

**A redirect is a positive test** — the redirect is the expected behaviour:

```json
[{"action": "goto", "url": "http://shop.example.com/"},
 {"action": "assert", "check": "url_starts_with", "expected": "https://"}]
```

**A 404 page:**

```json
[{"action": "goto", "url": "/no-such-page"},
 {"action": "assert", "check": "status_equals", "expected": 404},
 {"action": "assert", "check": "visible", "target": {"by": "role", "role": "heading", "name": "Page not found"}}]
```

**A form error (negative test):**

```json
[{"action": "goto", "url": "/register"},
 {"action": "click", "target": {"by": "role", "role": "button", "name": "Create account"}},
 {"action": "assert", "check": "text_contains", "target": {"by": "role", "role": "alert"}, "expected": "Email is required"}]
```

**Phone layout:**

```json
[{"action": "set_viewport", "width": 375, "height": 667},
 {"action": "goto", "url": "/"},
 {"action": "assert", "check": "visible", "target": {"by": "role", "role": "navigation"}},
 {"action": "assert", "check": "no_horizontal_scroll"}]
```
