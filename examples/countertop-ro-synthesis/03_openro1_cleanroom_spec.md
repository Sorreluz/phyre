# OpenRO-1: Synthesized "Best-of-Breed" Clean-Room Countertop RO Specification

> **Synthesis Objective:** Outperform the **AquaTru Carafe Alkaline**, **Bluevua RO100ROPOT-UV**, **Waterdrop A1/K19**, **SimPure Y9A**, and **Philips ADD6920** simultaneously—while avoiding active AquaTru patents (`US10532941B2`, `US11940317B1`) and cutting annual filter costs by >70%.

---

## 1. Target Performance Specifications (vs. AquaTru Carafe Alkaline)

| Specification | AquaTru Carafe Alkaline | **OpenRO-1 (Synthesized Target)** | Engineering Delta |
| :--- | :--- | :--- | :--- |
| **1.9 L Carafe Fill Time** | 10–15 min (35 GPD) | **~2.5–3.5 min** (300 GPD) | **4× faster** |
| **Pure-to-Waste Recovery** | 2.36:1 (brine recirculates!) | **3:1 to 4:1** (isolated brine tank) | Zero progressive feed scaling |
| **Pre-Mineral RO TDS** | 15–30+ ppm (TDS creep) | **< 10 ppm** (auto TDS-gated divert) | True under-sink RO purity |
| **Alkaline Mineralization** | Fixed pH+ (spikes to pH 10 new) | **Tunable 0–100% Bypass** (pH 7.5–8.8) | Dialed taste + pure mode for coffee/tea |
| **Post-RO Wetted Materials** | Borosilicate carafe (plastic spout) | **316L SS + Platinum Silicone + Borosilicate** | 100% plastic-free purified path |
| **Sanitation** | None | **275nm Quartz UV-C LED** (instant-on) | 99.99% microbial kill at dispense |
| **Noise Level** | 50–60 dBA | **< 42 dBA @ 1m** | BLDC soft-start + silicone cradle |
| **Overflow / Flood Safety** | Magnetic float (patented); no leak sensor | **Load Cell + Flow Meter + Drip-Pan Leak Sensor** | Zero magnets; <100ms flood shutoff |
| **Annual Filter Cost** | ~$150–$200/yr (proprietary) | **~$35–$55/yr** (open-standard cartridges) | **~75% lower TCO** |
| **Footprint (W × D × H)** | 7.5" × 14" × 13" | **7.8" × 13.8" × 14.2"** | Fits under standard 18" US cabinets |

---

## 2. Explicit Engineering Trade-off Resolutions

A naive "merge every feature" wishlist breaks physics. Here are the 4 explicit trade-offs resolved in `OpenRO-1`:

1. **Ambient Compact Core (v1) vs. Compressor Cold + Instant Hot (v2 Modular):**
   - *Conflict:* Adding an R600a refrigeration compressor (like Waterdrop A1) adds +12 lbs, +4" width, idle night-time compressor hum, and requires an internal plastic cold tank (destroying the glass-carafe zero-plastic advantage).
   - *Resolution:* **v1 (`OpenRO-1 Core`)** stays **24V DC / 72W**, whisper-quiet, and 100% plastic-free post-RO with a fridge-ready borosilicate glass carafe. An optional **v2 (`OpenRO-1 Hot`)** adds a compact 1800W 316L thick-film instant heater module on a separate AC safety PCB without sacrificing the glass-carafe architecture.
2. **300 GPD Speed vs. Acoustic Quietness:**
   - *Conflict:* Higher GPD pumps require higher flow (~1.6–2.0 L/min @ 75–90 PSI), which normally increases pump noise.
   - *Resolution:* Use a **24V Brushless DC (BLDC) 3-chamber diaphragm pump** driven via smooth PWM ramp (no brushed motor whine or start thump), suspended on **Shore-40A silicone shock mounts** inside an acoustic-foam-lined sub-enclosure, decoupled from the manifold via braided silicone jumper hoses.
3. **Open-Standard Filters vs. Tool-Free Replacement:**
   - *Conflict:* Standard 10" canister housings require bulky wrenches and leak if under-torqued; proprietary twist-locks cause vendor lock-in.
   - *Resolution:* Use **industry-standard NSF-certified 2.5"×10" inline quick-connect (1/4" John Guest push-to-connect) pre/post cartridges** and a **standard 2012-300GPD membrane housing** behind a magnetic front/side service door. Anyone can buy $8–$15 commodity cartridges from dozens of suppliers and swap them tool-free in 60 seconds.
4. **High Recovery (4:1) vs. Membrane Scaling:**
   - *Conflict:* Pushing 4:1 recovery on hard tap water (>400 ppm TDS) rapidly scales the RO membrane.
   - *Resolution:* **Adaptive Recovery Firmware** reads Raw TDS Probe #1:
     - Raw TDS < 250 ppm → target **3.5:1 – 4:1** recovery (standard flush)
     - Raw TDS 250–500 ppm → auto-steps to **2.5:1 – 3:1** + longer post-cycle membrane flush
     - Raw TDS > 500 ppm → **2:1** + proactive citric-acid descaling reminder

---

## 3. Clean-Room Hydraulic Schematic (`OpenRO-1`)

```mermaid
flowchart TB
    subgraph TANK["Removable Dual-Chamber Rear Tank (4.5L Total)"]
        RAW["Raw Tap Water Chamber\n(3.5 L)\nTop-Entry Dip Tube"]
        WASTE["Isolated Concentrate Chamber\n(1.0 L — Zero Brine Mixing!)"]
    end

    RAW -->|"Quick-Connect + Dry-Break"| SV1["SV1: Intake Isolation\nSolenoid (24V NC)"]
    SV1 --> TDS1["TDS1: Raw Water\nAC Conductivity Probe"]
    TDS1 --> PRE["Stage 1+2: Standard 2.5x10\n5um PP + Catalytic Carbon\n(Chloramine Rated)"]
    PRE --> PUMP["24V BLDC Quiet\n3-Chamber Booster Pump\n(75-90 PSI, PWM Soft-Start)"]
    PUMP --> CHECK1["Check Valve + Pressure\nTransducer (0-150 PSI)"]
    CHECK1 --> RO["Stage 3: Standard 2012\n300 GPD TFC RO Membrane"]

    RO -->|Concentrate Line| RESTRICT["Flow Restrictor (450 cc/min)\n+ Parallel SV2 Auto-Flush Solenoid"]
    RESTRICT --> WASTE

    RO -->|Permeate Line| TDS2["TDS2: Post-RO\nAC Conductivity Probe"]
    TDS2 --> SV3{"SV3: 3-Way Zero-TDS-Creep\nDivert Solenoid"}
    SV3 -->|"Startup Flush\n(TDS2 > 15 ppm)"| WASTE
    SV3 -->|"Clean Permeate\n(TDS2 <= 15 ppm)"| SPLIT{"Proportional Mineral\nBypass Valve\n(Pure vs. Alkaline)"}

    SPLIT -->|Alkaline Path| MIN["Stage 4: Balanced Calcite +\nMg Ceramic + VOC Carbon\n(NSF 42/61)"]
    SPLIT -->|Pure RO Bypass| MIX["316L SS Mixing Tee"]
    MIN --> MIX

    MIX --> TDS3["TDS3: Final Output\nAC Conductivity Probe"]
    TDS3 --> FLOW["Hall-Effect Micro-Turbine\nFlow Meter (mL Precision)"]
    FLOW --> UVC["Stage 5: 275nm Quartz\nUV-C LED Sterilizer"]
    UVC --> SPOUT["316L Stainless Overhanging\nDispense Spout (Open Deck)"]
    SPOUT -.->|"Gravity Pour\n(No Docked Receptacle!)"| GLASS["Any Glass Carafe (1.9L) or Mug\nSitting on HX711 Load-Cell Scale Deck"]
```

---

## 4. Electrical, Sensing & Control Architecture

```mermaid
flowchart LR
    PSU["External 24V 4A (96W)\nUL/CE Class II Adapter"] --> BUCK5["24V -> 5V / 3.3V\nBuck Converters"]
    PSU --> DRV["24V Power Stage\n(MOSFET PWM + Flyback Diodes)"]
    MCU["ESP32-S3-WROOM\n(Open-Source Firmware,\nLocal OLED + Optional Wi-Fi/BLE)"]

    subgraph SENSORS["Sensing & Safety Layer"]
        TDS["3x AC-Excited TDS Probes\n(Raw / Post-RO / Final)"]
        LOAD["HX711 Load Cell\n(Under Carafe Deck)"]
        FLOW["Hall Flow Meter\n(Volumetric Redundancy)"]
        PRES["0-150 PSI Pressure Sensor\n(Scale / Clog Detection)"]
        LEAK["Chassis Floor Capacitive\nLeak Strip (<2mL Trip)"]
        TANK_SW["Dual Non-Contact Capacitive\nTank Level Sensors (Raw Low / Waste Full)"]
    end

    subgraph ACTUATORS["24V Actuators"]
        PUMP["BLDC Booster Pump\n(PWM Speed Control)"]
        SV1["SV1 Intake Solenoid"]
        SV2["SV2 Membrane Flush Solenoid"]
        SV3["SV3 3-Way TDS Divert"]
        UVC["275nm UV-C LED Driver\n(Current-Monitored Fail-Safe)"]
    end

    SENSORS --> MCU
    MCU --> DRV --> ACTUATORS
    MCU <--> UI["1.54in OLED + Rotary Dial\n(Pure / Alkaline / Cup / Carafe / Descale)"]
```

### Firmware Safety & Zero-TDS-Creep State Machine
1. **`IDLE`:** All solenoids de-energized (SV1 closed = zero gravity siphon flood). Chassis leak strip polled continuously at 10 Hz.
2. **`PRE_CHECK`:** User presses Dispense (or auto-detects 1.9L carafe tare on load cell). Firmware verifies: `leak == false`, `raw_tank == OK`, `waste_tank != FULL`, `vessel_present == true`.
3. **`ZERO_CREEP_FLUSH`:** Opens `SV1` + sets `SV3` to Waste + opens `SV2` (high-velocity cross-flow membrane flush for 8s), then closes `SV2` and monitors `TDS2` until `TDS2 <= 15 ppm` (or 15s max).
4. **`DISPENSE`:** Switches `SV3` to Clean, energizes `UV-C LED` (verifies forward current draw so a dead UV LED triggers an alert!), ramps BLDC pump smoothly to target pressure (75–85 PSI). Monitors **both** `HX711 weight` and `Hall flow meter` — stops cleanly when target weight (e.g., 1900 g or 250 g mug) is reached OR if vessel is lifted mid-pour (< 150 ms cutoff!).
5. **`DEPRESSURIZE`:** Cuts pump, closes `SV1`, pulses `SV2` open for 1.0 second into waste chamber to bleed all residual line pressure (permanently eliminates AquaTru's pressure-locked tank bug!).
6. **`FAULT_LOCKOUT`:** Any leak detection, over-pressure (>120 PSI), dry-run (flow = 0 while pump active), or UV driver fault immediately cuts 24V power rail and displays plain-English diagnostic code.

---

## 5. Physical Validation Plan (Closing the Final 15–20% Gap)

Before mass production, build 2 benchtop prototypes using `04_bom_and_should_cost.csv` and validate:
1. **NSF/ANSI 58 Pre-Compliance Test:** Challenge with 750 ppm NaCl + lead/fluoride surrogate; verify >92% TDS rejection and recovery ratio across 10°C–25°C water temps.
2. **Hydrostatic & Fatigue Test:** 100,000 pressure cycles (0–100 PSI) + 3× burst test on fittings/manifold.
3. **Acoustic Bench Test:** Measure dBA at 1 meter in quiet room; tune silicone mount shore hardness (30A vs. 40A vs. 50A) and pump PWM frequency to beat 42 dBA.
4. **Remineralization Stability Curve:** Measure output pH & Mg/Ca across liters 1 → 1,500 to calibrate bypass dial markings and eliminate day-1 pH spikes.
5. **Formal FTO Patent Counsel Sign-Off:** Review final mechanical CAD against `US10532941B2` and `US11940317B1` claims prior to tooling.
