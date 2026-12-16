import { setTheme, useTheme } from "../theme.jsx";

/**
 * Interactive Sun / Moon toggle placed directly in the hero sky,
 * inspired by the "Click the Sun — Transform the Scene from Day to Night" motif.
 */
export function CelestialSwitch() {
  const theme = useTheme();
  const isDark = theme === "dark";

  return (
    <div className="celestial-wrap">
      <button
        type="button"
        className={"celestial-btn" + (isDark ? " night" : " day")}
        onClick={() => setTheme(isDark ? "light" : "dark")}
        title={isDark ? "Click the Moon to transform scene to Daylight" : "Click the Sun to transform scene to Nightfall"}
        aria-label={isDark ? "Switch to daylight light mode" : "Switch to nightfall dark mode"}
      >
        <span className="celestial-glow" aria-hidden="true" />
        {isDark ? (
          <svg className="celestial-svg" width="58" height="58" viewBox="0 0 64 64" fill="none">
            <circle cx="32" cy="32" r="22" fill="#2A3E59" fillOpacity="0.45" />
            <path
              d="M38.5 18.5A15.5 15.5 0 1046.5 41.5 12.2 12.2 0 0138.5 18.5z"
              fill="#F6D58E"
              stroke="#FFF4D6"
              strokeWidth="1.6"
              strokeLinejoin="round"
            />
            <circle cx="46" cy="18" r="1.7" fill="#FFF4D6" />
            <circle cx="51" cy="26" r="1.2" fill="#F6D58E" />
            <circle cx="17" cy="20" r="1.2" fill="#D5E4F0" />
            <path d="M22 14v3M20.5 15.5h3" stroke="#FFF4D6" strokeWidth="1.2" strokeLinecap="round" />
          </svg>
        ) : (
          <svg className="celestial-svg" width="58" height="58" viewBox="0 0 64 64" fill="none">
            <circle cx="32" cy="32" r="19" fill="#F9C74F" fillOpacity="0.22" />
            <circle cx="32" cy="32" r="12" fill="#F4B73F" stroke="#1E302C" strokeWidth="1.7" />
            <g stroke="#1E302C" strokeWidth="1.7" strokeLinecap="round">
              <path d="M32 10v5M32 49v5M10 32h5M49 32h5" />
              <path d="M16.4 16.4l3.6 3.6M44 44l3.6 3.6M47.6 16.4L44 20M20 44l-3.6 3.6" />
            </g>
          </svg>
        )}
      </button>

      <div className="celestial-note" aria-hidden="true">
        <svg className="celestial-arrow" width="38" height="24" viewBox="0 0 42 26" fill="none">
          <path
            d="M38 14C28 21 16 20 6 11"
            stroke="currentColor"
            strokeWidth="1.25"
            strokeDasharray="3 3"
            strokeLinecap="round"
          />
          <path d="M11 10L5.5 10.6L7.5 16" stroke="currentColor" strokeWidth="1.25" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        <div className="celestial-caption">
          <strong>{isDark ? "CLICK THE MOON" : "CLICK THE SUN"}</strong>
          <span>{isDark ? "TRANSFORM TO DAYLIGHT" : "TRANSFORM DAY TO NIGHT"}</span>
        </div>
      </div>
    </div>
  );
}

/**
 * Handcrafted full-width sanctuary horizon illustration framing the bottom of the hero:
 * blends pine groves + calm lake reflection + whitewashed Aegean coastal architecture + ink callouts.
 */
export function HorizonScene() {
  const theme = useTheme();
  const isDark = theme === "dark";

  const ink = isDark ? "#8EA8B5" : "#1E322D";
  const inkSoft = isDark ? "#4D6675" : "#4E6862";
  const cloudFill = isDark ? "#1B2C3B" : "#F6F3EB";
  const cloudHi = isDark ? "#223648" : "#FCFBF7";
  const pineMain = isDark ? "#203937" : "#9BBBA9";
  const pineDeep = isDark ? "#162A29" : "#7A9E8B";
  const pineLight = isDark ? "#2D4D49" : "#B9D1C3";
  const trunk = isDark ? "#3E342D" : "#7E5D4E";
  const wallFill = isDark ? "#1E2E3B" : "#FAF6EC";
  const wallShade = isDark ? "#162430" : "#EAE2D1";
  const domeFill = isDark ? "#3A79B8" : "#2574B8";
  const domeHi = isDark ? "#5CA1E3" : "#4A95D6";
  const roofFill = isDark ? "#8E4B3B" : "#C96A52";
  const windowGlow = isDark ? "#F5C469" : "#2574B8";
  const groundFill = isDark ? "#1D2C2B" : "#D6CBB8";
  const groundTop = isDark ? "#29403C" : "#9EB3A3";
  const waterTop = isDark ? "#112231" : "#96BBB9";
  const waterBot = isDark ? "#0C1824" : "#6D9BA0";
  const accent = isDark ? "#EE7A68" : "#DF6252";

  return (
    <div className="horizon-scene-wrap" aria-hidden="true">
      <svg
        className="horizon-scene-svg"
        viewBox="0 0 1440 310"
        fill="none"
        preserveAspectRatio="xMidYMax slice"
      >
        <defs>
          <linearGradient id="waterGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={waterTop} />
            <stop offset="100%" stopColor={waterBot} />
          </linearGradient>
          <linearGradient id="hillGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={isDark ? "#1E3140" : "#BFD4CE"} />
            <stop offset="100%" stopColor={isDark ? "#14222D" : "#D3E3DD"} />
          </linearGradient>
        </defs>

        {/* Stars in dark mode */}
        {isDark && (
          <g fill="#F4EFE6" opacity="0.72">
            <circle cx="145" cy="42" r="1.4" />
            <circle cx="290" cy="24" r="1.1" />
            <circle cx="430" cy="54" r="1.6" />
            <circle cx="575" cy="28" r="1.2" />
            <circle cx="710" cy="48" r="1.5" />
            <circle cx="845" cy="22" r="1.3" />
            <circle cx="980" cy="52" r="1.6" />
            <circle cx="1140" cy="32" r="1.2" />
            <circle cx="1310" cy="46" r="1.5" />
            <circle cx="640" cy="88" r="1.0" opacity="0.5" />
            <circle cx="910" cy="78" r="1.1" opacity="0.55" />
          </g>
        )}

        {/* Distant stylized clouds */}
        <g opacity={isDark ? "0.42" : "0.92"}>
          <path
            d="M110 245 Q125 182 195 188 Q230 132 308 150 Q360 112 435 148 Q490 142 528 190 Q585 184 612 245 Z"
            fill={cloudFill}
          />
          <path
            d="M845 245 Q875 184 940 190 Q985 135 1068 156 Q1132 118 1205 158 Q1268 150 1320 205 Q1375 202 1405 245 Z"
            fill={cloudFill}
          />
          <path
            d="M540 245 Q575 202 630 210 Q672 178 730 195 Q778 182 825 215 Q870 212 895 245 Z"
            fill={cloudHi}
          />
        </g>

        {/* Distant horizon hills */}
        <path
          d="M520 248 Q640 208 770 225 Q880 202 990 248 Z"
          fill="url(#hillGrad)"
          opacity="0.7"
        />

        {/* Flying birds */}
        <g stroke={inkSoft} strokeWidth="1.5" strokeLinecap="round" fill="none" opacity="0.75">
          <path d="M628 118 Q634 111 640 118 Q646 111 652 118" />
          <path d="M668 102 Q673 97 678 102 Q683 97 688 102" />
          <path d="M775 128 Q780 123 785 128 Q790 123 795 128" />
        </g>

        {/* Subtle architectural blueprint note lines in sky */}
        <g stroke={inkSoft} strokeWidth="1" strokeDasharray="3 4" opacity="0.55">
          <line x1="590" y1="248" x2="590" y2="188" />
          <circle cx="590" cy="185" r="2.5" fill={accent} stroke="none" />
          <line x1="870" y1="248" x2="870" y2="174" />
          <circle cx="870" cy="171" r="2.5" fill={domeHi} stroke="none" />
        </g>

        {/* LEFT SHORE: Quiet Place pine forest + cozy dock */}
        <g>
          {/* Back pine 1 */}
          <rect x="285" y="216" width="10" height="32" fill={trunk} stroke={ink} strokeWidth="1.6" />
          <path
            d="M290 112 L254 166 H270 L246 202 H265 L240 232 H340 L315 202 H334 L310 166 H326 Z"
            fill={pineDeep}
            stroke={ink}
            strokeWidth="1.8"
            strokeLinejoin="round"
          />

          {/* Main tall pine */}
          <rect x="128" y="212" width="16" height="38" fill={trunk} stroke={ink} strokeWidth="1.8" />
          <path
            d="M136 52 L96 112 H116 L84 156 H108 L74 198 H100 L66 234 H206 L172 198 H198 L164 156 H188 L156 112 H176 Z"
            fill={pineMain}
            stroke={ink}
            strokeWidth="2"
            strokeLinejoin="round"
          />
          {/* Pine light side accent */}
          <path d="M136 62 L114 106 M136 106 L104 150 M136 148 L96 192" stroke={pineLight} strokeWidth="2" strokeLinecap="round" opacity="0.65" />

          {/* Mid pine */}
          <rect x="218" y="218" width="13" height="30" fill={trunk} stroke={ink} strokeWidth="1.7" />
          <path
            d="M224 88 L190 140 H208 L180 180 H200 L172 228 H276 L248 180 H268 L240 140 H258 Z"
            fill={pineLight}
            stroke={ink}
            strokeWidth="1.9"
            strokeLinejoin="round"
          />

          {/* Outer left small pine */}
          <rect x="44" y="220" width="11" height="28" fill={trunk} stroke={ink} strokeWidth="1.6" />
          <path
            d="M50 128 L20 176 H36 L14 218 H86 L64 176 H80 Z"
            fill={pineDeep}
            stroke={ink}
            strokeWidth="1.8"
            strokeLinejoin="round"
          />

          {/* Shoreline bushes + wildflowers */}
          <path
            d="M18 248 Q40 226 68 238 Q95 222 126 238 Q162 225 198 240 Q235 228 272 240 Q315 228 355 248 Z"
            fill={pineDeep}
            stroke={ink}
            strokeWidth="1.7"
          />
          <circle cx="176" cy="228" r="5" fill={accent} stroke={ink} strokeWidth="1.4" />
          <path d="M176 233v13" stroke={ink} strokeWidth="1.5" />
          <circle cx="332" cy="233" r="4" fill={accent} stroke={ink} strokeWidth="1.3" />
          <path d="M332 237v10" stroke={ink} strokeWidth="1.4" />

          {/* Cozy minimal character sketching/fishing at edge of dock (Quiet Place nod) */}
          <g transform="translate(465, 198)">
            {/* Little stool/crate */}
            <rect x="-26" y="34" width="18" height="14" rx="2" fill={wallShade} stroke={ink} strokeWidth="1.5" />
            {/* Character body */}
            <rect x="4" y="24" width="22" height="22" rx="6" fill={accent} stroke={ink} strokeWidth="1.7" />
            {/* Head + bunny/hood silhouette */}
            <rect x="6" y="4" width="18" height="20" rx="8" fill={wallFill} stroke={ink} strokeWidth="1.7" />
            <ellipse cx="11" cy="-3" rx="3.2" ry="9" fill={wallFill} stroke={ink} strokeWidth="1.6" />
            <ellipse cx="19" cy="-3" rx="3.2" ry="9" fill={wallFill} stroke={ink} strokeWidth="1.6" />
            <circle cx="19" cy="13" r="1.4" fill={ink} />
            {/* Fishing rod / horizon pointer */}
            <path d="M24 32 L82 4" stroke={trunk} strokeWidth="2.1" strokeLinecap="round" />
            <path d="M82 4 L82 72" stroke={inkSoft} strokeWidth="1.1" strokeDasharray="2 2" />
          </g>

          {/* Left pier/bank */}
          <path d="M0 246 H538 V260 H0 Z" fill={groundFill} stroke={ink} strokeWidth="2" />
          <path d="M0 246 H538" stroke={groundTop} strokeWidth="4" />
        </g>

        {/* RIGHT SHORE: Wander the Horizon Aegean whitewashed architecture + companion pines */}
        <g>
          {/* Coastal stone quay */}
          <path d="M895 246 H1440 V260 H895 Z" fill={groundFill} stroke={ink} strokeWidth="2" />
          <path d="M895 246 H1440" stroke={groundTop} strokeWidth="4" />

          {/* Whitewashed Cycladic domed studio building */}
          <g transform="translate(940, 128)">
            {/* Back bell-tower / observatory */}
            <rect x="112" y="18" width="44" height="100" rx="3" fill={wallShade} stroke={ink} strokeWidth="1.9" />
            <path d="M114 18 Q134 -8 154 18 Z" fill={domeFill} stroke={ink} strokeWidth="1.9" />
            <path d="M134 -3 V-14 M129 -9 H139" stroke={ink} strokeWidth="1.7" strokeLinecap="round" />
            {/* Bell arch window */}
            <path d="M126 52 V38 A8 8 0 01142 38 V52 Z" fill={windowGlow} stroke={ink} strokeWidth="1.5" />

            {/* Main rounded domed pavilion */}
            <path d="M28 56 Q68 18 108 56 Z" fill={domeFill} stroke={ink} strokeWidth="1.9" />
            <path d="M46 46 Q68 28 86 42" stroke={domeHi} strokeWidth="2.4" strokeLinecap="round" opacity="0.65" />
            <path d="M18 56 H118 V118 H18 Z" fill={wallFill} stroke={ink} strokeWidth="1.9" />
            {/* Terracotta tiled side terrace */}
            <path d="M148 76 L192 76 L184 62 L152 62 Z" fill={roofFill} stroke={ink} strokeWidth="1.7" />
            <rect x="148" y="76" width="42" height="42" fill={wallFill} stroke={ink} strokeWidth="1.8" />
            {/* Arched doors & glowing windows */}
            <path d="M56 118 V92 A12 12 0 0180 92 V118 Z" fill={windowGlow} stroke={ink} strokeWidth="1.6" />
            <rect x="31" y="78" width="12" height="16" rx="2" fill={windowGlow} stroke={ink} strokeWidth="1.4" />
            <rect x="93" y="78" width="12" height="16" rx="2" fill={windowGlow} stroke={ink} strokeWidth="1.4" />
            <rect x="162" y="90" width="14" height="14" rx="2" fill={windowGlow} stroke={ink} strokeWidth="1.4" />
            {/* Cozy terrace umbrella */}
            <path d="M-24 88 Q-4 72 16 88 Z" fill={accent} stroke={ink} strokeWidth="1.6" />
            <path d="M-4 88 V118" stroke={ink} strokeWidth="1.7" />
          </g>

          {/* Companion pines on far right bridging Quiet Place + Horizon */}
          <rect x="1202" y="216" width="12" height="30" fill={trunk} stroke={ink} strokeWidth="1.6" />
          <path
            d="M1208 110 L1176 160 H1192 L1168 198 H1188 L1164 232 H1252 L1228 198 H1248 L1224 160 H1240 Z"
            fill={pineLight}
            stroke={ink}
            strokeWidth="1.8"
            strokeLinejoin="round"
          />

          <rect x="1312" y="210" width="16" height="38" fill={trunk} stroke={ink} strokeWidth="1.8" />
          <path
            d="M1320 62 L1284 118 H1302 L1272 160 H1296 L1264 202 H1290 L1258 234 H1382 L1350 202 H1376 L1344 160 H1368 L1338 118 H1356 Z"
            fill={pineMain}
            stroke={ink}
            strokeWidth="2"
            strokeLinejoin="round"
          />

          <circle cx="916" cy="232" r="4.5" fill={accent} stroke={ink} strokeWidth="1.4" />
          <path d="M916 237v10" stroke={ink} strokeWidth="1.4" />
        </g>

        {/* WATER BAND + REFLECTIONS + TINY BOAT */}
        <g>
          <rect x="0" y="259" width="1440" height="52" fill="url(#waterGrad)" />
          <line x1="0" y1="259" x2="1440" y2="259" stroke={ink} strokeWidth="2" />

          {/* Tiny wooden sailboat drifting on the water (Wander the Horizon nod) */}
          <g transform="translate(705, 244)">
            <path d="M-24 14 Q0 24 24 14 L18 22 H-18 Z" fill={wallShade} stroke={ink} strokeWidth="1.7" strokeLinejoin="round" />
            <path d="M0 14 V-16" stroke={ink} strokeWidth="1.7" strokeLinecap="round" />
            <path d="M2 -14 L19 8 H2 Z" fill={wallFill} stroke={ink} strokeWidth="1.5" strokeLinejoin="round" />
            <path d="M-2 -8 L-14 8 H-2 Z" fill={accent} fillOpacity="0.85" stroke={ink} strokeWidth="1.4" strokeLinejoin="round" />
          </g>

          {/* Horizontal water shimmer & reflections */}
          <g stroke={isDark ? "#9DC4DC" : "#F8F6F0"} strokeWidth="1.6" strokeLinecap="round" opacity={isDark ? "0.35" : "0.62"}>
            <line x1="88" y1="274" x2="185" y2="274" />
            <line x1="250" y1="286" x2="345" y2="286" />
            <line x1="465" y1="276" x2="520" y2="276" />
            <line x1="595" y1="292" x2="660" y2="292" />
            <line x1="680" y1="273" x2="742" y2="273" />
            <line x1="785" y1="285" x2="862" y2="285" />
            <line x1="975" y1="275" x2="1080" y2="275" />
            <line x1="1150" y1="290" x2="1245" y2="290" />
            <line x1="1300" y1="276" x2="1370" y2="276" />
          </g>
          {/* Warm reflection under character / dome */}
          <g stroke={accent} strokeWidth="1.5" strokeLinecap="round" opacity="0.45">
            <line x1="472" y1="268" x2="492" y2="268" />
            <line x1="476" y1="276" x2="488" y2="276" />
          </g>
          {isDark && (
            <g stroke="#F5C469" strokeWidth="1.6" strokeLinecap="round" opacity="0.5">
              <line x1="992" y1="268" x2="1028" y2="268" />
              <line x1="1002" y1="277" x2="1024" y2="277" />
              <line x1="1062" y1="269" x2="1082" y2="269" />
            </g>
          )}
        </g>
      </svg>
    </div>
  );
}
