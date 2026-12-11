/**
 * The guided story's steps, read by guide.js. Each step names what to light up (`target`: an element of this page, of
 * the form frame or of the side panel frame), a short caption, what to click (`click`) and why it matters (`why`).
 * A step with `act` is done by the visitor's own click or by Next (which presses it for them); `done` says when it
 * has happened, and `auto` moves on by itself once it does. An `own` step waits for the visitor's own click: the
 * extension counts only a person's press of Submit, never a script's. Everything named here is made up.
 */
(function () {
  'use strict';
  const page = (sel) => () => document.querySelector(sel);
  const form = (sel) => () => { try { return document.getElementById('form-frame').contentDocument.querySelector(sel); } catch { return null; } };
  const panel = (sel) => () => { try { return document.getElementById('panel-frame').contentDocument.querySelector(sel); } catch { return null; } };
  const s = () => (globalThis.JWTry ? globalThis.JWTry.state() : {});
  const on = (app) => s().app === app && document.getElementById('panel-frame').dataset.app === app;
  const press = (find) => () => { const b = find(); if (b) b.click(); };
  // the panel's Fill button, or the whole panel while it reads and fills
  const lit = () => panel('#lead-go')() || document.getElementById('panel-frame');
  // the drafts have landed: the years and project answers are in and the panel has stopped suggesting
  const drafted = () => ['#years', '#proud'].every((sel) => !!(form(sel)() || {}).value) && !panel('#suggest-progress')();
  const typed = () => (s().typed && s().typed.has('initech:years'));

  globalThis.TRY_GUIDE = [
    { id: 'welcome', mood: 'waving', target: page('.browser'), title: 'A job application, with you in charge',
      text: 'On the left, a made-up application at Initech. On the right, the real jobwatch side panel, running in this tab.',
      why: 'Everyone here is invented, and nothing you type leaves this tab.' },
    { id: 'icon', mood: 'curious', target: page('.chrome .ext'), title: 'It opens from Chrome\'s toolbar',
      text: 'In Chrome, the jobwatch icon in the toolbar opens this panel beside any application form.',
      why: 'You stay on the company\'s own form: no copying between tabs.' },
    { id: 'fill', mood: 'eager', target: lit, ready: panel('#lead-go'), title: 'One press fills the form',
      click: 'Fill this application', where: 'in the panel',
      why: 'It reads every question and puts in what it knows: your details, your resume, answers you gave before.',
      act: press(panel('#lead-go')), auto: true,
      done: () => on('initech') && s().step >= 2 && drafted() },
    { id: 'tags', mood: 'focused', target: form('#proud'), side: 'below', title: 'Drafts come in marked',
      text: 'Drafted answers carry a tag. Hover the Check tag beside the project answer to see what the draft is built on.',
      why: 'Nothing goes out unread: a draft stays marked until you edit or confirm it.' },
    { id: 'pay', mood: 'counting', target: panel('#waiting'), title: 'Pay waits for your click',
      text: 'jobwatch suggests a figure from the posting\'s own range and holds it here.',
      click: 'Put in form', where: 'on the panel\'s card',
      why: 'Some sites save a box the moment it changes, so pay never goes in by itself.',
      act: press(panel('#waiting .put')), auto: true,
      done: () => on('initech') && !!(form('[name=salary]')() || {}).value },
    { id: 'edit', mood: 'focused', target: form('[name=years]'), side: 'below', title: 'Make it yours',
      text: 'Change the years answer to your own words. Type over it, or let Next type the suggested edit.',
      why: 'jobwatch keeps what you send, so your words, not the draft, shape the next form.',
      act: () => globalThis.JWTry.tryEdit(), done: typed },
    { id: 'peek', mood: 'detective', target: () => (document.getElementById('peek').hidden ? page('#peek-btn')() : page('#peek')()),
      title: 'What can Initech\'s page see?', click: 'Peek', where: 'under the window',
      why: 'The tags sit in closed boxes: the page never sees your notes, your resume lines or the word jobwatch.',
      act: press(page('#peek-btn')), done: () => !document.getElementById('peek').hidden },
    { id: 'send', mood: 'eager', target: form('.submit'), title: 'You press Submit',
      click: 'Submit application', where: 'at the end of the form',
      why: 'jobwatch never presses a page\'s buttons, and counts only your own press. When the thank-you shows, it records the application for you.',
      own: true, auto: true, done: () => s().step >= 3 || s().app === 'globex' },
    { id: 'kept', mood: 'cheering', target: page('#notes'), title: 'What jobwatch kept',
      text: 'Here is what you sent, with your own words lit up. The panel says the application is recorded.',
      why: 'Voluntary questions, like veteran status, are never kept.' },
    { id: 'next', mood: 'curious', target: page('#next-app'), title: 'On to the next company',
      click: 'Next application: Globex', where: 'under the window',
      why: 'A new form with its own wording: watch what your Initech answers do.',
      act: press(page('#next-app')), auto: true, done: () => on('globex') },
    { id: 'fill2', mood: 'eager', target: lit, ready: panel('#lead-go'), title: 'Fill the new form',
      click: 'Fill this application', where: 'in the panel',
      why: 'A question you answered comes back as you sent it; a reworded one is drafted from your answer.',
      act: press(panel('#lead-go')), auto: true, done: () => on('globex') && !!page('.notes-title')() && drafted() },
    { id: 'carried', mood: 'hopeful', target: form('[name=years]'), side: 'below', title: 'Your edit, carried over',
      text: 'Globex asks the years question in other words, so jobwatch drafted it from what you sent Initech. Its tag names your earlier answer.',
      why: 'Every edit you make teaches the next application.' },
    { id: 'send2', mood: 'eager', target: form('.submit'), title: 'Send this one too',
      click: 'Submit application', where: 'at the end of the form',
      why: 'Two applications, and the second started from the first.',
      own: true, auto: true, done: () => !document.getElementById('end').hidden },
    { id: 'end', mood: 'cheering', target: page('#end .endcard'), title: 'That\'s jobwatch',
      text: 'Free and open source, on your own computer, with drafts from the model you choose. The install steps are right here.',
      why: 'Explore the page on your own now, or restart the story.' },
  ];
})();
