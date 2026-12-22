// The stylesheets of the lock and the login screen read back into rules, for the tests and
// for the fake greeter (which lays its prompt out from the sheet that is loaded, as St does).

/** [{selectors: [...], decls: {property: value}}] in the order of the text. */
export function rulesOf(css) {
    const plain = css.replace(/\/\*[\s\S]*?\*\//g, '');
    return [...plain.matchAll(/([^{}]+){([^{}]*)}/g)].map(([, sel, body]) => ({
        selectors: sel.split(',').map(s => s.trim()).filter(s => s),
        decls: Object.fromEntries(body.split(';').map(d => d.trim()).filter(d => d)
            .map(d => [d.slice(0, d.indexOf(':')).trim(), d.slice(d.indexOf(':') + 1).trim()])),
    }));
}

/** What the last rule naming exactly this selector says for the property, or undefined. */
export function valueOf(rules, selector, property) {
    return rules.findLast(r => r.selectors.includes(selector) && property in r.decls)?.decls[property];
}
