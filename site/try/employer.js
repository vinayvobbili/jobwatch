/**
 * The made-up employer's own script. It sends nothing anywhere: Submit shows a thank-you in place. It also answers
 * the demo's "What can the employer's page see?" by looking at its own page, the way any script of the employer's
 * could.
 */
(function () {
  'use strict';
  const form = document.querySelector('form');
  const thanks = document.getElementById('thanks');

  // What the form sends, read the way the employer's server would get it: name, value (a file by its name)
  function sent() {
    const out = [];
    for (const [name, value] of new FormData(form)) {
      const el = form.elements[name];
      const box = el && el.length && !el.tagName ? el[0] : el;
      const label = box && box.closest('fieldset') ? box.closest('fieldset').querySelector('legend').textContent
        : (box && box.labels && box.labels[0] ? box.labels[0].textContent : name);
      const text = value instanceof File ? value.name : String(value);
      if (text.trim()) out.push({ question: label.replace(/\s*\*\s*$/, '').trim(), answer: text });
    }
    return out;
  }

  form.addEventListener('submit', (e) => {
    e.preventDefault();
    const answers = sent();
    form.hidden = true;
    thanks.hidden = false;
    window.scrollTo({ top: 0, behavior: 'smooth' });
    try { window.parent.JWTry.onEmployerSent(answers); } catch { /* opened on its own */ }
  });

  // what a script on this page sees of jobwatch's marks: their host boxes, their (closed) roots, the outlines
  window.employerView = function () {
    const hosts = [...document.body.children].filter((n) => n.tagName === 'DIV' && !n.id && !n.className && n.style.position === 'absolute');
    const outlined = [...form.querySelectorAll('input, textarea, select, fieldset, div')].filter((n) => n.style.outline);
    return {
      hosts: hosts.length,
      sample: hosts[0] ? hosts[0].outerHTML : '',
      shadowRoot: hosts[0] ? String(hosts[0].shadowRoot) : '',
      outlines: outlined.length,
      outline: outlined[0] ? outlined[0].style.outline : '',
      saysJobwatch: document.body.innerHTML.toLowerCase().includes('jobwatch'),
      selection: String(getSelection()),
    };
  };
})();
