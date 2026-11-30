# PrintNC ATC — LinuxCNC 2.9.10 + QtVCP (QtDragon HD)

Clean, modular LinuxCNC 2.9 configuration for a 5-joint (`XYYZA`) PrintNC CNC router with Rack ATC, YL620 RS485 VFD, toolsetter, 3D touch probe, and PWM laser running on a Raspberry Pi 5 (`PREEMPT_RT`) + Mesa 7i96 (`10.10.10.10`) with **QtDragon HD** (`1920x1200`).

---

## Structure

```text
PrintNC_ATC_qtvcp/
├── PrintNC_qtvcp.ini        # Main INI (LinuxCNC 2.9 + qtvcp qtdragon_hd)
├── rack_tc.ini              # ATC rack pocket coordinates (#INCLUDE)
├── YL620.ini                # mb2hal Modbus RS485 VFD config (slave 10)
├── tool.tbl                 # Tool table (Z offsets start at 0.0 for G53 Z auto-measure)
├── hal/
│   ├── 00_components.hal    # All loadrt + ordered servo-thread addf
│   ├── 01_base_mesa.hal     # Watchdog, E-stop, coolant, halui signals
│   ├── 02_axes.hal          # X, Y, Y2, Z, A PID + stepgen + homing
│   ├── 03_spindle_yl620.hal # YL620 Modbus run/stop/dir + RPM feedback & at-speed
│   ├── 04_atc_io.hal        # ATC solenoids, drawbar sensors, M6 loopbacks
│   ├── 05_probes.hal        # Debounced probe routing + T1 spindle interlock
│   ├── 06_laser.hal         # Laser PWM (5 kHz) + SSR enable
│   ├── postgui.hal          # QtDragon HD spindle & external Z-offset pins
│   └── shutdown.hal         # Clean shutdown hook
├── python/
│   ├── toplevel.py          # Remap entry point
│   ├── remap.py
│   └── stdglue.py           # LinuxCNC 2.9.10 generator change_prolog/change_epilog
└── subroutines/
    ├── rack_tool_change.ngc # M6 remap (always measures cutters after swap)
    ├── tool_drop.ngc
    ├── tool_pickup.ngc
    ├── tool_pocket_get_coordinates.ngc
    ├── measure_tool.ngc     # MDI macro: measure current cutter on toolsetter
    ├── calibrate_probe_z.ngc# MDI macro: one-time T1 3D probe Z calibration
    ├── pnc_tc_manual.ngc    # MDI macro: manual drawbar release/lock
    └── on_abort.ngc         # Safe abort handler (M5 + solenoids off)
```

---

## Mesa 7i96 I/O Map

| Pin / Signal | Function | Notes |
|---|---|---|
| `gpio.000.in_not` | X Home | `JOINT_0` (`HOME = 1335.0`, `HOME_SEQUENCE = 1`) |
| `gpio.001.in_not` | Y Home | `JOINT_1` (`HOME_OFFSET = 1.0`, `HOME_SEQUENCE = -2`) |
| `gpio.002.in_not` | Y2 Home | `JOINT_2` (`HOME_OFFSET = 0.0`, `HOME_SEQUENCE = -2`) |
| `gpio.003.in_not` | Z Home | `JOINT_3` (`HOME = 0.0`, `HOME_SEQUENCE = 0`) |
| `gpio.004.in_not` | Toolsetter | Active when `tool != T1` & spindle OFF |
| `gpio.005.in_not` | 3D Touch Probe (`T1`) | Active when `tool == T1` (or `M64 P5`) & spindle OFF |
| `gpio.007.in` | `ATC_tool_in` (`motion.digital-in-01`) | Drawbar tool-present sensor |
| `gpio.008.in` | `ATC_tool_open` (`motion.digital-in-02`) | Drawbar open sensor |
| `ssr.00.out-00` | `SPINDLE_RELEASE` (`M64/M65 P0`) | Pneumatic drawbar release |
| `ssr.00.out-01` | `SPINDLE_LOCK` (`M64/M65 P1`) | Pneumatic drawbar lock |
| `ssr.00.out-02` | `SPINDLE_CLEAN` (`M64/M65 P2`) | Air blast taper clean |
| `ssr.00.out-03` | `TOOL_RACK` (`M64/M65 P3`) | Rack dust cover / auxiliary |
| `ssr.00.out-04` + `pwmgen.00` | Laser Enable & PWM (`M67 E0 Q...`) | 5 kHz PWM, scale `0..100` |

---

## Smart Probe Protection & Spindle Interlock

`hal/05_probes.hal` replaces manual `M64 P4/P5` gating in macros so QtDragon's built-in **VersaProbe** works out of the box while preventing noise triggers and crashes:

1. **5 ms Debounce (`debounce.0.delay = 5`):** Filters EMI spikes on both `gpio.004.in_not` and `gpio.005.in_not`.
2. **Tool-Based Routing (`iocontrol.0.tool-number`):**
   - When **`T1`** (3D touch probe) is loaded, `gpio.005.in_not` is routed to `motion.probe-input` and the toolsetter is ignored.
   - When **`T0` or `T2..T31`** is loaded, only the toolsetter (`gpio.004.in_not`) is routed to `motion.probe-input` so an unplugged 3D probe (`in_not = TRUE`) never blocks `G38.2` tool measurement. (`M64 P5` can still force-enable the 3D probe temporarily for testing.)
3. **Spindle-On Probe Mute:** `motion.probe-input` is forced `FALSE` whenever `spindle.0.on` is `TRUE`.
4. **3D Probe Spindle Lockout:** `spindle.0.inhibit` is latched `TRUE` whenever `T1` is loaded, making it impossible to start the spindle with the 3D probe in the collet.

---

## One-Time `T1` (3D Probe) Calibration

All tool offsets in `tool.tbl` start at `Z0.0` because this configuration uses a consistent **absolute `G53 Z` scale** (`rack_tool_change.ngc` stores `[G54_Z_offset + G92_Z_offset + #5063]`), independent of your current workpiece `G54 Z=0`.

- Every cutter (`T2`–`T31`, rack or `P98` hand-loaded) is **automatically measured on every `M6`**.
- `T1` (3D probe on `P99`, `TYPE = 17`) is **never** sent to the toolsetter. To align `T1` with your cutters once:
  1. Load and auto-measure any cutter (e.g. `T2 M6`) and touch it off on a flat scrap block to set `G54 Z = 0`.
  2. Run `T1 M6` to load the 3D touch probe and jog the stylus ~5–15 mm above that **same** block.
  3. Click **Calibrate Probe Z** (or run `O<calibrate_probe_z> call` in MDI).

---

## First-Test Checklist

Launch with:
```bash
linuxcnc ~/linuxcnc/configs/PrintNC_ATC_qtvcp/PrintNC_qtvcp.ini
```

1. **Homing & Axes:** Release E-stop, power on machine, run Home All (`Z -> Y+Y2 -> X -> A`) and verify soft limits and jog directions.
2. **Probes in HAL / QtDragon:** With `T0`, tap the toolsetter and verify probe LED lights up in QtDragon. Run `M61 Q1` (without spindle running), trigger the 3D probe, and verify both probe LED and spindle inhibit work. Run `M61 Q0` afterward.
3. **VFD Check (`YL620`):** With spindle empty (`T0`), command `M3 S6000` -> verify forward rotation, RPM readout updates, and `M5` stops the VFD cleanly. *(Note: `spindle.0.at-speed` uses `near` against `YL620.R_ActualFreq`; if the VFD breaker is powered off while dry-running G-code with `M3 S...`, `G1` moves will wait for spindle-at-speed.)*
4. **ATC Dry Test (No Tools):** Verify `[VERSA_TOOLSETTER]` (`X = 25.0`, `Y = 0.0`, top surface `25.0 mm` above wasteboard, `Z = -10.0` start, `MAXPROBE = 125.0`), then test `T2 M6` with empty spindle and finger ready on E-stop to confirm safe Z clearance, drop/pickup path, and toolsetter approach before running live tools.

---

## Manual Hand-Tool Change Flow (`P98` / `P99`)

Tools assigned to `P98` (`TYPE = 1`, measured) or `P99` (`TYPE = 17`, e.g. `T1` 3D probe) do not reside in the rack and trigger QtDragon HD's built-in `ToolDialog` via `subroutines/handtool_confirm.ngc` (`hal/postgui.hal` connects `motion.analog-out-01`, `motion.digital-out-06`, and `motion.digital-in-03` to `hal_manualtoolchange.{number,change,changed}`):

1. **Drop old hand tool (`rack_drop_handtool`):** Moves to `X=217, Y=8, Z=-10`, prompts with **OK** before opening the drawbar for `[RACK_TC]HANDTOOL_OPEN_TIME` (`5.0` s), then checks `ATC_tool_in` (`M66 P1 L0`) and loops with a prompt if the tool is still detected.
2. **Load new hand tool (`rack_pickup_handtool`):** Moves to `X=217, Y=8, Z=-10`, displays tool number + comment from `tool.tbl` with **OK**, opens drawbar for `HANDTOOL_OPEN_TIME` (`5.0` s), locks (`SPINDLE_LOCK` 0.5 s), pauses 2 s for hands clear, and checks `ATC_tool_in` (prompting **OK** if no tool is detected before retracting).
3. Automatic rack pockets (`P1`–`P23`, `TYPE = 0`) run without prompts as before.
