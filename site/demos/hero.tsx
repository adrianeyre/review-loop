// The hero: one pull request, from a first review to an approval, on its
// GitHub page. A system story with no cursor, built like the Stageshow
// skill's `hero-demo` gold (a pinned window, a terminal coming forward) in
// the `fade-crop` layout.
//
// Beats, about 14 seconds:
// 1. The reviewer's round 1 lands on the timeline: changes requested, with
//    two must-fix findings.
// 2. The coder's terminal comes forward: it reads the findings, edits,
//    runs the tests and pushes, then goes back.
// 3. The coder's reply lands: fixed in a commit.
// 4. The reviewer's round 2 lands: approved. A notice says so. It holds,
//    then the timeline empties, which is the reset.
//
// Real strings: the PR, the review headings, the findings, the reply, the
// terminal's lines and the notice. Everything else is filler. The default
// pair is shown (ChatGPT reviews, Claude codes); the page says any
// provider can take either role.
import type { ReactNode } from "react";
import { Check, GitPullRequest, MessageSquareWarning } from "lucide-react";
import {
  Avatar,
  Bar,
  Collapse,
  Stage,
  States,
  Text,
  Toast,
  Window,
  type Act,
  type Layout,
} from "../stageshow/kit";
import { usePaused } from "./motion";
import { usePageTheme } from "./theme";
import "./hero.css";

type Status = "open" | "changes" | "fixing" | "rereview" | "approved";

interface S {
  status: Status;
  /** Which timeline entries are showing. */
  round1: boolean;
  fixed: boolean;
  round2: boolean;
  /** The coder's terminal is in front, and how many of its lines have run. */
  live: boolean;
  lines: number;
  notice: boolean;
}

const START: S = {
  status: "open",
  round1: false,
  fixed: false,
  round2: false,
  live: false,
  lines: 0,
  notice: false,
};
const POSTER: S = {
  ...START,
  status: "approved",
  round1: true,
  fixed: true,
  round2: true,
  notice: true,
};

const STATUS: Record<Status, { text: string; tone: string }> = {
  open: { text: "Open", tone: "success" },
  changes: { text: "Changes requested", tone: "danger" },
  fixing: { text: "Coder fixing", tone: "warning" },
  rereview: { text: "Re-reviewing", tone: "info" },
  approved: { text: "Approved", tone: "approved" },
};

const LIVE = [
  { mark: "›", text: "Read 2 findings from round 1" },
  { mark: "›", text: "Edit src/cart/total.ts  +14 −3" },
  { mark: "✓", text: "pnpm test  128 passed" },
  { mark: "✓", text: "Pushed 3f9c2a1 to feat/discounts" },
];

async function script(a: Act<S>): Promise<void> {
  await a.wait(500);
  a.mark("round-1");
  await a.set({ status: "changes", round1: true });
  await a.wait(1800);
  a.mark("fix");
  await a.set({ status: "fixing", live: true });
  await a.wait(500);
  for (let i = 1; i <= LIVE.length; i++) {
    await a.set({ lines: i });
    await a.wait(i === LIVE.length ? 1100 : 750);
  }
  await a.set({ live: false });
  await a.wait(300);
  await a.set({ fixed: true });
  await a.wait(900);
  a.mark("rereview");
  await a.set({ status: "rereview" });
  await a.wait(1300);
  a.mark("approved");
  await a.set({ status: "approved", round2: true });
  await a.wait(500);
  await a.set({ notice: true });
  await a.wait(2600);
  // The timeline empties and the notice goes with it; the terminal's lines
  // are cleared while it is out of sight.
  await a.set({ round1: false, fixed: false, round2: false, notice: false });
  await a.wait(700);
  await a.snap({ status: "open", lines: 0 });
}

function StatusLabel({ status }: { status: Status }) {
  const { text, tone } = STATUS[status];
  return (
    <span className="rl-label" data-tone={tone}>
      {status === "approved" ? (
        <Check size={12} strokeWidth={2.5} />
      ) : (
        <GitPullRequest size={12} strokeWidth={2.25} />
      )}
      {text}
    </span>
  );
}

function Entry({
  who,
  heading,
  verdict,
  children,
}: {
  who: string;
  heading: string;
  verdict?: { text: string; tone: string };
  children?: ReactNode;
}) {
  return (
    <div className="hero-entry">
      <Avatar name={who} size={28} />
      <div className="hero-card">
        <div className="hero-card-head">
          <span className="hero-who">{who}</span>
          <span className="hero-heading">{heading}</span>
          {verdict !== undefined && (
            <span className="rl-label" data-tone={verdict.tone}>
              {verdict.text}
            </span>
          )}
        </div>
        {children}
      </div>
    </div>
  );
}

function Finding({ path, title }: { path: string; title: string }) {
  return (
    <div className="hero-finding">
      <MessageSquareWarning size={13} strokeWidth={2} />
      <span className="hero-finding-text">
        <span className="hero-finding-title">{title}</span>
        <span className="hero-path">{path}</span>
      </span>
    </div>
  );
}

function Timeline({ s, layout }: { s: S; layout: Layout }) {
  const wide = layout === "wide";
  return (
    <div className="hero-timeline">
      <Collapse open={s.round1} reveal="clip">
        <Entry
          who="ChatGPT"
          heading={wide ? "review: round 1 of 10" : "round 1"}
          verdict={{ text: "Changes requested", tone: "danger" }}
        >
          <Finding
            path="src/cart/total.ts:42"
            title="must-fix: discount applied after tax"
          />
          {wide && (
            <Finding
              path="src/cart/total.test.ts"
              title="must-fix: no test for a 100% discount"
            />
          )}
        </Entry>
      </Collapse>
      <Collapse open={s.fixed} reveal="clip">
        <Entry
          who="Claude"
          heading={wide ? "replied to 2 findings" : "replied"}
        >
          <p className="hero-reply">
            🛠️ Fixed in 3f9c2a1: tax now applies to the discounted total.
          </p>
        </Entry>
      </Collapse>
      <Collapse open={s.round2} reveal="clip">
        <Entry
          who="ChatGPT"
          heading={wide ? "review: round 2 of 10" : "round 2"}
          verdict={{ text: "Approved", tone: "approved" }}
        >
          <p className="hero-reply">
            Both findings addressed. Nothing left to change.
          </p>
        </Entry>
      </Collapse>
      {[180, 140].map((w, i) => (
        <div key={i} className="hero-entry hero-entry--filler">
          <Bar w={28} h={28} r={14} tone={1} />
          <span className="hero-filler">
            <Bar w={w} h={7} tone={2} />
            <Bar w={w - 50} h={6} tone={1} />
          </span>
        </div>
      ))}
    </div>
  );
}

export default function HeroDemo() {
  const theme = usePageTheme();
  // Paused, the stage has no script, so it shows its poster: the approval.
  // A fresh stage (its key) rather than taking the script from a running
  // one, which the kit doesn't expect.
  const paused = usePaused();
  return (
    <Stage<S>
      key={paused ? "still" : "playing"}
      width={720}
      height={460}
      compact={{ below: 640, width: 358, height: 400 }}
      initial={START}
      poster={POSTER}
      script={paused ? undefined : script}
      theme={theme}
      className="rl hero-demo"
    >
      {(s, _rect, layout) => (
        <>
          <div className="rl-fade">
            <Window
              url="github.com/acme/web-shop/pull/42"
              className="hero-window"
            >
              <div className="hero-page">
                <div className="hero-head">
                  <Text className="hero-title">
                    {layout === "wide"
                      ? "Apply discounts before tax #42"
                      : "Discounts before tax #42"}
                  </Text>
                  <States
                    className="hero-status"
                    align="start"
                    value={s.status}
                    states={{
                      open: <StatusLabel status="open" />,
                      changes: <StatusLabel status="changes" />,
                      fixing: <StatusLabel status="fixing" />,
                      rereview: <StatusLabel status="rereview" />,
                      approved: <StatusLabel status="approved" />,
                    }}
                  />
                </div>
                <div className="hero-tabs">
                  <span className="hero-tab" data-on>
                    Conversation
                  </span>
                  <Bar w={52} h={6} tone={2} />
                  <Bar w={44} h={6} tone={2} />
                  {layout === "wide" && <Bar w={60} h={6} tone={2} />}
                </div>
                <Timeline s={s} layout={layout} />
                <Toast
                  className="hero-notice"
                  show={s.notice}
                  icon={<Check size={14} strokeWidth={2.5} />}
                >
                  Approved after 2 rounds
                </Toast>
              </div>
            </Window>
          </div>

          <Window
            chrome="terminal"
            title="Claude · coder"
            className="hero-live"
            data-show={s.live || undefined}
          >
            <div className="hero-live-body">
              {LIVE.map((line, i) => (
                <Collapse key={line.text} open={s.lines > i} reveal="clip">
                  <div
                    className="hero-live-line"
                    data-ok={line.mark === "✓" || undefined}
                  >
                    <span className="hero-live-mark">{line.mark}</span>
                    {line.text}
                  </div>
                </Collapse>
              ))}
            </div>
          </Window>
        </>
      )}
    </Stage>
  );
}
