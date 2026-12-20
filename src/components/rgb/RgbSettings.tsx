import t from "../../i18n/i18n";
import {
  ToggleField,
  SliderField,
  ButtonItem,
  gamepadSliderClasses,
} from "@decky/ui";
import { FC, CSSProperties, useState, useEffect } from "react";
import { useRgb, useRgbMode } from "../../hooks/rgb";
import RgbModeSlider from "./RgbModeSlider";
import { RgbModes, ControllerType } from "../../backend/constants";
import { IoMdArrowDropdown, IoMdArrowDropup } from "react-icons/io";
import { STICK_IMAGE_DATA_URI } from "../../logoData";
import { getSettings } from "../../backend/utils";
import { call } from "@decky/api";
import { getCurrentLanguage } from "../../i18n/i18n";

const labelMap = {
  RIGHT: "Right",
  LEFT: "Left",
};

const HIDE_COLOR_PICKER_MODES = [RgbModes.DYNAMIC, RgbModes.SPIRAL];

const CONIC_RAINBOW =
  "conic-gradient(from 0deg, hsl(0, 100%, 55%), hsl(60, 100%, 55%), hsl(120, 100%, 55%), hsl(180, 100%, 55%), hsl(240, 100%, 55%), hsl(300, 100%, 55%), hsl(360, 100%, 55%))";

export const RgbSettings: FC<{ controller: ControllerType }> = ({
  controller,
}) => {
  const rgb = useRgb(controller);
  const separateRgbManagementEnabled = false;
  const { enabled, brightness, speed, hue } = rgb.rgbInfo;
  const [showOptions, setShowOptions] = useState(true);
  const [mode] = useRgbMode(controller);

  const [syncColoredToggles, setSyncColoredTogglesState] = useState(() => {
    try {
      return window.localStorage.getItem("LEGO_SYNC_COLORED_TOGGLES") === "true";
    } catch (e) {
      return false;
    }
  });

  useEffect(() => {
    getSettings()
      .then((s: any) => {
        if (s && s.syncColoredToggles !== undefined) {
          setSyncColoredTogglesState(Boolean(s.syncColoredToggles));
          try {
            window.localStorage.setItem(
              "LEGO_SYNC_COLORED_TOGGLES",
              s.syncColoredToggles ? "true" : "false"
            );
          } catch (e) {
            console.error("Failed to save LEGO_SYNC_COLORED_TOGGLES to localStorage:", e);
          }
        }
      })
      .catch((err: any) => console.error("get_settings error:", err));
  }, []);

  const handleSyncColoredTogglesChange = (checked: boolean) => {
    setSyncColoredTogglesState(checked);
    try {
      window.localStorage.setItem(
        "LEGO_SYNC_COLORED_TOGGLES",
        checked ? "true" : "false"
      );
    } catch (e) {
      console.error("Failed to save LEGO_SYNC_COLORED_TOGGLES to localStorage:", e);
    }
    call("set_sync_colored_toggles", checked).catch((err: any) =>
      console.error("set_sync_colored_toggles error:", err)
    );
  };

  const label = separateRgbManagementEnabled
    ? `${labelMap[controller]} Controller LED`
    : "Controller LED";

  const normBrightness = Math.max(0.18, Math.min(1, (brightness ?? 50) / 100));
  const durationSec = (
    Math.max(0.6, 4.4 - ((speed ?? 50) / 100) * 3.6) * 3.5
  ).toFixed(2);

  const STICK_PX = 49;
  const STICK_R = STICK_PX / 2;
  const LED_GLOW_IN = Number((STICK_R * 0.74).toFixed(2));
  const LED_RING_IN = Number((STICK_R * 0.78).toFixed(2));
  const LED_RING_OUT = Number((STICK_R * 0.93).toFixed(2));
  const LED_GLOW_OUT = Number((STICK_R * 1.0).toFixed(2));
  const LED_RING_SIZE = Number((LED_RING_OUT * 2).toFixed(2));

  const ledHue = mode === RgbModes.DYNAMIC ? 0 : (hue ?? 0);
  const ledMain = `hsl(${ledHue}, 100%, 55%)`;
  const ledBright = `hsl(${ledHue}, 100%, 62%)`;
  const ledGlowAlpha = (a: number) =>
    mode === RgbModes.SPIRAL
      ? `rgba(255, 255, 255, ${a})`
      : `hsla(${ledHue}, 100%, 55%, ${a})`;
  const ledGlowAlphas = mode === RgbModes.SPIRAL ? [0.35, 0.12] : [0.5, 0.22];

  const ledAnim =
    mode === RgbModes.SPIRAL
      ? `legoRgbSpiral ${durationSec}s linear infinite`
      : mode === RgbModes.DYNAMIC
      ? `legoRgbDynamic ${durationSec}s linear infinite`
      : mode === RgbModes.PULSE
      ? `legoRgbPulse ${durationSec}s ease-in-out infinite`
      : undefined;

  const renderStickPreview = (key: string) => (
    <div
      key={key}
      style={{
        position: "relative",
        width: "56px",
        height: "64px",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
      }}
    >
      <div
        style={{
          position: "absolute",
          top: "50%",
          left: "50%",
          width: "46px",
          height: "46px",
          transform: "translate(-50%, -50%) translateY(10px)",
          borderRadius: "50%",
          background:
            "radial-gradient(circle, rgba(0,0,0,0.5) 0%, rgba(0,0,0,0.18) 55%, rgba(0,0,0,0) 72%)",
          zIndex: 0,
          pointerEvents: "none",
        }}
      />

      <img
        src={STICK_IMAGE_DATA_URI}
        alt={key}
        style={{
          position: "absolute",
          top: "50%",
          left: "50%",
          width: `${STICK_PX}px`,
          height: `${STICK_PX}px`,
          transform: "translate(-50%, -50%)",
          borderRadius: "50%",
          objectFit: "contain",
          zIndex: 1,
          pointerEvents: "none",
        }}
      />

      <div
        style={{
          position: "absolute",
          inset: 0,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          zIndex: 2,
          pointerEvents: "none",
          opacity: mode === RgbModes.PULSE ? undefined : normBrightness,
        }}
      >
        <div
          style={{
            position: "relative",
            width: `${STICK_PX}px`,
            height: `${STICK_PX}px`,
            animation: ledAnim,
          }}
        >
          <div
            style={{
              position: "absolute",
              inset: 0,
              borderRadius: "50%",
              background: `radial-gradient(circle ${LED_GLOW_OUT}px at center, transparent ${LED_GLOW_IN}px, ${ledGlowAlpha(ledGlowAlphas[0])} ${LED_GLOW_IN}px, ${ledGlowAlpha(ledGlowAlphas[1])} ${LED_RING_OUT}px, transparent ${LED_GLOW_OUT}px)`,
            }}
          />
          <div
            style={{
              position: "absolute",
              top: "50%",
              left: "50%",
              width: `${LED_RING_SIZE}px`,
              height: `${LED_RING_SIZE}px`,
              transform: "translate(-50%, -50%)",
              borderRadius: "50%",
              background:
                mode === RgbModes.SPIRAL
                  ? CONIC_RAINBOW
                  : `radial-gradient(circle ${LED_RING_OUT}px at center, ${ledBright} ${LED_RING_IN}px, ${ledMain} ${LED_RING_OUT}px)`,
              maskImage: `radial-gradient(circle ${LED_RING_OUT}px at center, transparent ${LED_RING_IN}px, #000 ${LED_RING_IN}px, #000 ${LED_RING_OUT}px, transparent ${LED_RING_OUT}px)`,
            } as CSSProperties}
          />
        </div>
      </div>

      <div
        style={{
          position: "absolute",
          top: "50%",
          left: "50%",
          width: "30px",
          height: "30px",
          transform: "translate(-50%, -50%)",
          borderRadius: "50%",
          background: [
            "radial-gradient(circle at 36% 32%, rgba(255,255,255,0.16) 0%, rgba(255,255,255,0.05) 42%, rgba(255,255,255,0) 70%)",
            "radial-gradient(circle, rgba(0,0,0,0.6) 0%, rgba(0,0,0,0.28) 55%, rgba(0,0,0,0) 78%)",
            "radial-gradient(circle, #0a0a0e 0%, #18181e 45%, #2c2c34 80%, #40404a 100%)",
          ].join(", "),
          boxShadow: "inset 0 0 0 1px rgba(255,255,255,0.10)",
          zIndex: 3,
          pointerEvents: "none",
        }}
      />
    </div>
  );

  return (
    <>
      <ToggleField
        label={label}
        checked={enabled}
        onChange={rgb.setEnabled}
        bottomSeparator={enabled ? "none" : "thick"}
      />
      {enabled && (
        <>
          <ButtonItem
            layout={"below"}
            bottomSeparator={showOptions ? "none" : "thick"}
            style={{
              width: "100%",
              height: "20px",
              display: "flex",
              justifyContent: "center",
              alignItems: "center",
            }}
            onClick={() => setShowOptions(!showOptions)}
          >
            {showOptions ? <IoMdArrowDropup /> : <IoMdArrowDropdown />}
          </ButtonItem>
        </>
      )}
      {showOptions && enabled && (
        <>
          <div
            style={{
              display: "flex",
              flexDirection: "row",
              alignItems: "center",
              justifyContent: "space-between",
              width: "100%",
              boxSizing: "border-box",
              padding: "8px 18px 4px 18px",
            }}
          >
            {renderStickPreview("left-stick")}
            {renderStickPreview("right-stick")}
          </div>

          <RgbModeSlider controller={controller} />
          <SliderField
            label={`Brightness`}
            valueSuffix="%"
            value={brightness}
            showValue={true}
            min={1}
            max={100}
            validValues="range"
            bottomSeparator={"none"}
            onChange={(value) => rgb.updateBrightness(value)}
          ></SliderField>
          {mode !== RgbModes.SOLID && (
            <SliderField
              label={t("RGB_SPEED", "Speed")}
              valueSuffix="%"
              value={speed}
              showValue={true}
              min={1}
              max={100}
              validValues="range"
              onChange={(value) => rgb.setSpeed(value)}
            ></SliderField>
          )}
          {!HIDE_COLOR_PICKER_MODES.includes(mode) && (
            <>
              <div className="ColorPicker_HSlider">
                <SliderField
                  showValue
                  label={t("RGB_HUE", "Hue")}
                  value={hue}
                  min={0}
                  max={359}
                  validValues="range"
                  bottomSeparator="none"
                  onChange={(value) => rgb.setHue(value)}
                />
              </div>
              {(mode === RgbModes.SOLID || mode === RgbModes.PULSE) && (
                <ToggleField
                  label={
                    getCurrentLanguage() === "es"
                      ? "Vincular con CSS Loader (Colored Toggles)"
                      : "Sync with CSS Loader (Colored Toggles)"
                  }
                  description={
                    getCurrentLanguage() === "es"
                      ? "Actualiza el color de Colored Toggles al tono del stick"
                      : "Updates Colored Toggles color to match stick hue"
                  }
                  checked={syncColoredToggles}
                  onChange={handleSyncColoredTogglesChange}
                  bottomSeparator="thick"
                />
              )}
            </>
          )}
          <style>
            {`
            @keyframes legoRgbPulse {
              0%, 100% {
                opacity: ${Math.max(0.10, normBrightness * 0.16).toFixed(2)};
                transform: scale(0.95);
              }
              50% {
                opacity: ${normBrightness.toFixed(2)};
                transform: scale(1.05);
              }
            }
            @keyframes legoRgbDynamic {
              0% {
                filter: hue-rotate(0deg);
              }
              100% {
                filter: hue-rotate(360deg);
              }
            }
            @keyframes legoRgbSpiral {
              0% {
                transform: rotate(0deg);
              }
              100% {
                transform: rotate(360deg);
              }
            }
            .ColorPicker_HSlider .${gamepadSliderClasses.SliderTrack} {
              background: linear-gradient(
                to right,
                hsl(0, 100%, 50%),
                hsl(60, 100%, 50%),
                hsl(120, 100%, 50%),
                hsl(180, 100%, 50%),
                hsl(240, 100%, 50%),
                hsl(300, 100%, 50%),
                hsl(360, 100%, 50%)
              ) !important;
              --left-track-color: #0000 !important;
              --colored-toggles-main-color: #0000 !important;
            }
          `}
          </style>
        </>
      )}
    </>
  );
};
