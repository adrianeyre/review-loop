// The review-loop website's enhancements, which Vite bundles with the
// demos. The page works without them: the policies and the changelog are
// read at the foot of the page. With them, there are a menu button on
// phones, copy buttons on every command and settings block, and the footer
// bar's policies and changelog open in dialogs, as on the AI Office website.
// Nothing is stored: the page sets no cookies and uses no browser storage.

const icon = (name: string): string =>
  `<svg class="icon" aria-hidden="true" focusable="false"><use href="#i-${name}" /></svg>`;

/** The element `event` happened on, when it is one. */
const targetOf = (event: Event): Element | null =>
  event.target instanceof Element ? event.target : null;

const announcer = document.getElementById("announcer");

/** Says `message` to screen readers, through the page's status region. */
function announce(message: string): void {
  if (announcer === null) return;
  announcer.textContent = "";
  // Emptied first, so the same message is read again.
  setTimeout(() => {
    announcer.textContent = message;
  }, 50);
}

/* ---------- Dialogs ---------- */

interface Dialog {
  readonly dialog: HTMLDialogElement;
  readonly heading: HTMLHeadingElement;
  readonly body: HTMLDivElement;
  readonly foot: HTMLDivElement;
  readonly open: () => void;
}

/**
 * A modal dialog on the platform's <dialog>, as the app's: a title with a
 * close button, a body that scrolls on its own and takes focus, and a
 * footer. It moves focus in, closes on Escape and on the backdrop, and
 * hands focus back to whatever opened it.
 */
function makeDialog({
  id,
  title,
  closeLabel,
  className = "",
}: {
  id: string;
  title: string;
  closeLabel: string;
  className?: string;
}): Dialog {
  const dialog = document.createElement("dialog");
  dialog.className = `dialog ${className}`.trim();
  const titleId = `${id}-dialog-title`;
  dialog.setAttribute("aria-labelledby", titleId);

  const head = document.createElement("div");
  head.className = "dialog-head";
  const heading = document.createElement("h2");
  heading.id = titleId;
  heading.textContent = title;
  const close = document.createElement("button");
  close.type = "button";
  close.className = "icon-button";
  close.dataset["close"] = "";
  close.setAttribute("aria-label", closeLabel);
  close.innerHTML = icon("x");
  head.append(heading, close);

  // Focusable, so the keyboard can scroll it (WCAG 2.1.1).
  const body = document.createElement("div");
  body.className = "dialog-body";
  body.setAttribute("role", "region");
  body.setAttribute("aria-labelledby", titleId);
  body.tabIndex = 0;

  const foot = document.createElement("div");
  foot.className = "dialog-foot";
  dialog.append(head, body, foot);

  let returnTo: HTMLElement | null = null;
  const open = () => {
    returnTo =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null;
    dialog.showModal();
    close.focus();
  };
  dialog.addEventListener("close", () => {
    returnTo?.focus();
    returnTo = null;
  });
  dialog.addEventListener("click", (event) => {
    // A click on the backdrop lands on the dialog element itself.
    if (event.target === dialog || targetOf(event)?.closest("[data-close]")) {
      dialog.close();
    }
  });
  document.body.append(dialog);
  return { dialog, heading, body, foot, open };
}

function closeButton(): HTMLButtonElement {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "button";
  button.dataset["close"] = "";
  button.textContent = "Close";
  return button;
}

/* ---------- The menu button, on phones ---------- */

const toggle = document.querySelector<HTMLButtonElement>(".menu-toggle");
const nav = document.getElementById("site-nav");
if (toggle !== null && nav !== null) {
  const phone = matchMedia("(max-width: 52rem)");
  const isOpen = () => nav.classList.contains("is-open");
  const setOpen = (open: boolean) => {
    nav.classList.toggle("is-open", open);
    toggle.setAttribute("aria-expanded", String(open));
    toggle.setAttribute(
      "aria-label",
      open ? "Close the menu" : "Open the menu",
    );
    toggle.innerHTML = icon(open ? "x" : "menu");
  };
  const sync = () => {
    toggle.hidden = !phone.matches;
    if (!phone.matches) setOpen(false);
  };
  toggle.addEventListener("click", () => {
    setOpen(!isOpen());
  });
  nav.addEventListener("click", (event) => {
    if (targetOf(event)?.closest("a")) setOpen(false);
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && isOpen()) {
      setOpen(false);
      toggle.focus();
    }
  });
  // A click anywhere else closes it. By the click's path, not its target:
  // the button's icon is replaced as it opens, so the target is gone.
  document.addEventListener("click", (event) => {
    const path = event.composedPath();
    if (isOpen() && !path.includes(nav) && !path.includes(toggle)) {
      setOpen(false);
    }
  });
  phone.addEventListener("change", sync);
  sync();
}

/* ---------- Copy buttons on every command ---------- */

document.querySelectorAll("pre").forEach((pre, index) => {
  const wrapper = document.createElement("div");
  wrapper.className = "code-block";
  pre.before(wrapper);
  wrapper.append(pre);

  const button = document.createElement("button");
  button.type = "button";
  button.className = "copy-button";
  button.setAttribute("aria-label", "Copy this block");
  button.title = "Copy";
  button.innerHTML = icon("copy");
  if (pre.id === "") pre.id = `code-${String(index + 1)}`;
  button.setAttribute("aria-describedby", pre.id);
  wrapper.append(button);

  let timer: ReturnType<typeof setTimeout> | undefined;
  button.addEventListener("click", () => {
    // Without the prompts' `$ `, which are not part of the commands.
    const copy = pre.cloneNode(true) as HTMLElement;
    copy.querySelectorAll(".prompt").forEach((prompt) => {
      prompt.remove();
    });
    navigator.clipboard.writeText(copy.textContent.trim()).then(
      () => {
        button.dataset["copied"] = "";
        button.innerHTML = icon("check");
        announce("Copied to the clipboard.");
        clearTimeout(timer);
        timer = setTimeout(() => {
          delete button.dataset["copied"];
          button.innerHTML = icon("copy");
        }, 2000);
      },
      () => {
        announce("Could not copy: select the text and copy it instead.");
      },
    );
  });
});

/* ---------- The footer bar's height ---------- */

// The page keeps room for the fixed footer bar (styles.css), so it never
// covers content or a focused control; on a phone the bar can wrap onto a
// second line, so its real height is measured.
const legalBar = document.getElementById("legal-bar");
if (legalBar !== null) {
  const measure = () => {
    document.documentElement.style.setProperty(
      "--legal-bar-height",
      `${String(legalBar.offsetHeight)}px`,
    );
  };
  new ResizeObserver(measure).observe(legalBar);
  measure();
}

/* ---------- The policies, in dialogs ---------- */

const policies = new Map<string, Dialog>();
document.querySelectorAll<HTMLElement>(".policy").forEach((section) => {
  const policy = makeDialog({
    id: section.id,
    title: section.querySelector("h2")?.textContent ?? "",
    closeLabel: section.dataset["closeLabel"] ?? "Close",
  });
  const body = section.querySelector(".policy-body");
  if (body !== null) policy.body.append(...body.childNodes);
  policy.foot.append(closeButton());
  policies.set(section.id, policy);
});
document.getElementById("policies")?.remove();

// The footer bar's links become buttons that open them.
document
  .querySelectorAll<HTMLAnchorElement>("a[data-policy]")
  .forEach((link) => {
    const policy = policies.get(link.dataset["policy"] ?? "");
    if (policy === undefined) return;
    const button = document.createElement("button");
    button.type = "button";
    button.className = link.className;
    button.setAttribute("aria-haspopup", "dialog");
    button.textContent = link.textContent;
    button.addEventListener("click", policy.open);
    link.replaceWith(button);
  });

// An address that names a policy, such as #privacy-policy or #changelog,
// opens it.
const openFromAddress = () => {
  const policy = policies.get(location.hash.slice(1));
  if (policy !== undefined && !policy.dialog.open) policy.open();
};
addEventListener("hashchange", openFromAddress);
openFromAddress();
