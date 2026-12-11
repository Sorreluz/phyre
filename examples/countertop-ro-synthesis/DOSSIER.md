# OpenRO-1 — 7-Stage Physical Reverse Engineering & Synthesis Dossier

> **Category:** countertop RO water purifier  
> **Anchor Product:** AquaTru Carafe Alkaline (Model AT100)  
> **Pipeline Readiness:** 7/7 stages complete | Verified Claims: 12 | Inferred: 1 | Logged Physical Unknowns: 9

---

## Stage 1: OSINT Deconstruction (Benchmark Products)

| Product | Brand | Retail (USD) | Annual Consumables | OEM / Factory Clues | Certifications |
| :--- | :--- | ---: | ---: | :--- | :--- |
| **AquaTru Carafe Alkaline** *(Anchor)* | AquaTru (Ideal Living, LLC) | \$379 | \$180/yr | Guangdong Lesso Water Purification Technology Co., Ltd. (China), Zhangzhou iHastek Inc. / iHastek (Malaysia) Sdn Bhd | IAPMO NSF/ANSI 42, NSF/ANSI 53, NSF/ANSI 58, NSF/ANSI 372, NSF/ANSI 401, NSF/ANSI P473 |
| **Bluevua RO100ROPOT-UV** | Bluevua (Kflow HK) | \$349 | \$120/yr | Kflow (HK) Limited ODM | SGS / NSF-58 standard tested |
| **Waterdrop A1** | Waterdrop | \$599 | \$130/yr | Qingdao Ecopure Filter Co., Ltd. | SGS tested, NSF/ANSI 372 |
| **SimPure Y9A / Y7P** | SimPure | \$329 | \$110/yr | China ODM | SGS / NSF 58 tested |
| **Philips ADD6920** | Philips | \$499 | \$140/yr | AquaShield Health Technology (Philips licensee) | SGS tested, Aquaporin Inside licensed |

### AquaTru Carafe Alkaline Evidence Breakdown
- **[VERIFIED]** **Dimensions:** 13in H x 14in D x 7.5in W (~9 lbs empty) *(src: Official AquaTru Manual)*
- **[VERIFIED]** **Capacity:** 2.5L raw Tritan tank / 1.9L borosilicate glass carafe *(src: Official AquaTru Spec)*
- **[VERIFIED]** **Filtration Speed:** ~35 GPD nominal (~10-15 min per 1.9L carafe) *(src: Independent Lab Review)*
- **[VERIFIED]** **Recovery Ratio:** 70.2% (~2.36:1 pure-to-concentrate via brine recirculation) *(src: WaterFilterGuru / Spec)*
- **[VERIFIED]** **Power Input:** External 24V DC adapter *(src: AquaTru Support)*
- **[VERIFIED]** **Alkaline Mineral Release:** ~20 mg/L Mg, ~0.5 mg/L Ca, ~1 mg/L K, ~3 mg/L HCO3 (pH 8.0-9.5 after initial 9.5-10+ spike) *(src: AquaTru EU Technical Sheet)*
- **[INFERRED]** **Acoustic Noise:** ~50-60 dBA during active pumping *(src: User Reviews & Teardowns)*
- **Explicit Physical Unknowns (OSINT Gap):**
  - `[UNKNOWN]` Exact injection-molded manifold internal channel geometry, draft angles, and wall thicknesses
  - `[UNKNOWN]` Exact O-ring elastomer compound (EPDM vs Viton vs silicone) and radial squeeze percentages
  - `[UNKNOWN]` Exact MCU part number and firmware debounce/flush timing constants
  - `[UNKNOWN]` Exact booster pump OEM part number and PSI-vs-flow curve
  - `[UNKNOWN]` Exact mineral media weight ratio inside the Stage 4 pH+ VOC cartridge

### Bluevua RO100ROPOT-UV Evidence Breakdown
- **[VERIFIED]** **Rated Speed:** 100 GPD (~5-8 min per glass carafe) *(src: Bluevua Spec)*
- **[VERIFIED]** **Sanitation & Telemetry:** Integrated UV-C + live TDS display + auto-flush against TDS creep *(src: Bluevua Spec / Reviews)*
- **Explicit Physical Unknowns (OSINT Gap):**
  - `[UNKNOWN]` Exact UV-C LED optical dosage (mJ/cm^2) at max flow

### Waterdrop A1 Evidence Breakdown
- **[VERIFIED]** **Waste Architecture:** Dual-chamber separated rear raw/waste tank (zero brine mixing) *(src: Waterdrop Manual)*
- **[VERIFIED]** **Thermal Engine:** Compressor cold (41F) + instant hot (203F) + OLED + Night Mode *(src: Waterdrop Spec)*
- **Explicit Physical Unknowns (OSINT Gap):**
  - `[UNKNOWN]` Exact compressor acoustic spectrum in quiet studios

### SimPure Y9A / Y7P Evidence Breakdown
- **[VERIFIED]** **Rated Speed & Recovery:** 300 GPD direct flow (Y9A) / up to 4:1 pure-to-drain (Y7P) *(src: SimPure Spec)*
- **Explicit Physical Unknowns (OSINT Gap):**
  - `[UNKNOWN]` Long-term membrane rejection decay at 4:1 on >400 ppm tap water

### Philips ADD6920 Evidence Breakdown
- **[VERIFIED]** **Membrane Tech:** Aquaporin Inside biomimetic RO + 3-sec instant thick-film hot + 6L rear tank *(src: Philips SG Spec)*
- **Explicit Physical Unknowns (OSINT Gap):**
  - `[UNKNOWN]` Licensing cost per element for Aquaporin flat-sheet membrane

### Mined Field Failure Modes

| Failure Mode | Severity | Affected Products | Root Cause | Clean-Room Fix |
| :--- | :--- | :--- | :--- | :--- |
| **Countertop Floods from Sticking Tank Poppet Valves** | `CRITICAL` | AquaTru Carafe, Bluevua RO100ROPOT, Philips ADD6920 | Bottom spring-loaded tank valves misalign or stick open; no chassis floor leak cutoff. | Guided double-O-ring dry-break tank bay + normally-closed intake solenoid (SV1) + chassis capacitive leak strip (<100ms cutoff). |
| **Pressure-Locked Tank Connector** | `HIGH` | AquaTru Carafe | Trapped residual hydraulic pressure behind check valves after pump shutdown. | Firmware triggers 1.0-second depressurization pulse via SV2 flush solenoid into waste chamber on every pump stop. |
| **TDS Creep & Progressive Hard-Water Scaling** | `HIGH` | AquaTru Carafe, Waterdrop K19, SimPure Y9A | Recirculating brine into raw tank concentrates CaCO3; idle diffusion spikes initial permeate TDS to 15-30+ ppm. | Physically isolated dual-chamber feed/concentrate tank + 3-way TDS-gated permeate divert solenoid (SV3) + adaptive recovery by raw TDS. |
| **50-60 dBA Pump Buzzing & Countertop Vibration** | `MEDIUM` | AquaTru Carafe, Bluevua, Waterdrop A1, SimPure, Philips | Low-cost brushed diaphragm pumps rigidly bolted to thin resonant ABS enclosures. | 24V BLDC 3-chamber soft-start pump suspended on Shore-40A silicone cradle + braided silicone flex jumpers (<42 dBA target). |
| **Predatory Filter Lock-In & Day-1 Alkaline pH-10 Spike** | `MEDIUM` | AquaTru Carafe Alkaline, All 5 incumbents | Proprietary molded twist-lock housings ($150-$200/yr) and unbuffered passive mineral beds. | Open-standard NSF-certified 2.5x10 inline & 2012-300GPD cartridges (~$45/yr) + proportional Pure/Alkaline bypass dial with live Post-Mineral TDS. |

---

## Stage 2: Subsystem Matrix & Patent FTO Fence Map

| Subsystem | Incumbent Winner | Synthesized Clean-Room Approach |
| :--- | :--- | :--- |
| **Filtration & Membrane Speed** | SimPure Y9A / Philips ADD6920 | Open-standard 2012-300GPD TFC RO membrane (~2.5-3.5 min per 1.9L carafe) + 2.5x10 catalytic carbon pre-filter. |
| **Waste & Scaling Control** | Waterdrop A1 + Bluevua Auto-Flush | Dual-chamber isolated raw (3.5L) / concentrate (1.0L) tank + 3-way TDS-gated startup flush + adaptive recovery. |
| **Post-RO Vessel & Sanitation** | Bluevua RO100ROPOT-UV | 100% plastic-free post-RO path (316L SS / platinum silicone / borosilicate carafe) + inline 275nm quartz UV-C LED. |
| **Remineralization UX** | AquaTru pH+ Mineral Profile (improved) | Dry NSF-certified Ca/Mg/VOC cartridge paired with a 0-100% proportional bypass dial + live Post-Mineral TDS sensor. |
| **Overflow & Leak Safety** | Clean-Room Breakthrough | Hardened IP67 HX711 load cell (with mechanical overload stops) + Hall flow meter + chassis drip-pan leak strip. |

### Patent Freedom-to-Operate (FTO) Fence Map

| Patent | Assignee | Risk | Litigated? | Eliminated Claim Element(s) | Clean-Room Design-Around |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `US10532941B2` | Aqua Tru, LLC | `CRITICAL` | YES | Detachable second receptacle (purified supply water) docked to base | Use an overhanging direct-dispense 316L spout above an open drip/scale deck — zero docked/plumbed purified receptacle on the base. |
| `US11940317B1` | Aqua Tru, LLC | `HIGH` | No | Magnetic float assembly disposed inside receptacle; Base magnetic/reed sensor detecting float position to stop pump | Zero magnets and zero floats in the glass carafe; use hardened under-deck HX711 load cell + inline Hall micro-turbine flow meter. |
| `US11097225B1` | Aqua Tru, LLC | `MEDIUM` | No | Single-tank brine recirculation loop | Eliminate brine recirculation entirely via a physically separated dual-chamber feed/concentrate tank. |

---

## Stage 3: First-Principles & Idiot-Index Audit

### Fundamental Physics & Chemistry Limits
- Osmotic pressure of 300-500 ppm tap water is only ~4-6 PSI (0.25-0.40 bar); 75-90 PSI operating pressure is driven by small membrane surface area, not thermodynamics.
- Maximum safe RO recovery is bounded by CaCO3/silica saturation at the membrane boundary layer: soft water (<200 ppm) supports 4:1, while hard water (>500 ppm) physically requires ~2:1 or antiscalant to prevent crystallization.
- Gravity flood prevention: fluid cannot siphon upward over a tank rim without sustained negative pressure, whereas bottom poppet valves fail-open under hydrostatic head.
- Acoustic energy scales with reciprocating pressure ripple and structural coupling into thin plastic panels.

### Raw-Atom Floor & Idiot Index
- **Hardware Raw Material Floor:** \$19.87 vs. Market Retail \$379.00 → **Idiot Index = 19.07x**
- **Assessment:** HIGH opportunity (>12x): Heavy retail/brand/packaging markup or over-complex assembly.
- **Consumable Idiot Index:** \$180.00/yr ÷ \$4.20 raw = **42.86x** — Razor-and-blade alert: consumables carry a 42.86x Idiot Index — open-standard or drop-in bare media is a massive customer wedge.

### Assumption-Breaking First-Principles Proposals
- **`FP-1` — Top-Draw Over-Rim Suction (Delete Bottom Tank Valve):**
  - *Incumbent Assumption:* Removable raw tanks must dock via spring-loaded poppet valves in the tank floor.
  - *First-Principles Truth:* Routing intake upward over the tank rim eliminates hydrostatic head leakage—gravity literally cannot flood the counter.
  - *Proposed Breakthrough:* Replace bottom tank poppet valve with an overhead dip-tube suction intake.
- **`FP-2` — Stoichiometric Liquid Mineral Micro-Dosing:**
  - *Incumbent Assumption:* Remineralization must use passive solid mineral rocks that spike pH to 10 on day 1 and fade by month 6.
  - *First-Principles Truth:* Constant-concentration liquid dosing (MgCl2/CaCl2/KHCO3) maintains exact ion molarity independent of flow dwell time.
  - *Proposed Breakthrough:* Peristaltic/piezo micro-doser injecting 0.2 mL liquid mineral concentrate per liter.
- **`FP-3` — Open-Standard Drop-In Cartridges (Break 43x Consumable Idiot Index):**
  - *Incumbent Assumption:* Countertop ROs require proprietary twist-lock plastic cartridge shells costing $150-$200/yr.
  - *First-Principles Truth:* Filtration performance depends on media chemistry and contact time, not custom bayonet molds.
  - *Proposed Breakthrough:* Standard NSF-certified 2.5x10 inline quick-connect cartridges + reusable 2012-300GPD pressure vessel (~$45/yr).
- **`FP-4` — Under-Deck HX711 Load Cell + Flow Meter (Replace Patented Magnetic Float):**
  - *Incumbent Assumption:* Glass carafes need an internal magnetic float and reed switch to stop overflow.
  - *First-Principles Truth:* Gravimetric mass measurement (1 g = 1 mL H2O) is non-contact and works with any glass carafe or mug.
  - *Proposed Breakthrough:* Strain-gauge load cell beneath the open dispense deck paired with an inline Hall flow meter.
- **`FP-5` — Isolated BLDC Soft-Start Hydraulics + 316L Plastic-Free Post-RO Path:**
  - *Incumbent Assumption:* Countertop ROs must use $5 brushed pumps rigidly mounted to ABS shells and plastic internal plumbing.
  - *First-Principles Truth:* Brushless sinusoidal drive + Shore-40A elastomer isolation decouples vibration below 42 dBA; 316L/borosilicate eliminates post-RO polymer leaching.
  - *Proposed Breakthrough:* 24V BLDC 3-chamber pump on silicone suspension + 316L stainless/platinum-silicone post-RO path + 3x AC TDS probes.

---

## Stage 4: Chesterton's Fence / Red-Team Audit (Why Didn't Funded Incumbents Build This?)

| ID | Proposal | Why Incumbents Didn't Build It | Bucket | Verdict | Mitigation / Action |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `FP-1` | **Top-Draw Over-Rim Suction (Delete Bottom Tank Valve)** | Diaphragm booster pumps have poor dry self-priming suction lift—lifting the tank introduces air, causing airlock, cavitation buzz, and awkward dip-tube cleaning. | `PHYSICS_TRAP` | **`KEEP_HARDENED`** | Do NOT use unprimed overhead dry suction. Either integrate a lid-mounted mini submersible priming impeller, OR retain a guided double-O-ring bottom dry-break coupler backed by a normally-closed intake solenoid (SV1) + $1 chassis leak strip. |
| `FP-2` | **Stoichiometric Liquid Mineral Micro-Dosing** | Concentrated liquid mineral reservoirs grow biofilm/bacteria, clog micro-nozzles with dried salt crust, add a second pump + calibration drift, and fail NSF/ANSI 58/42 certification easily. | `CERT_LIABILITY` | **`REJECT`** | Reject liquid micro-dosing for v1. Keep a dry NSF-certified Calcite/Mg-Ceramic solid cartridge and solve day-1 pH spikes with a simple 0-100% proportional bypass valve + live Post-Mineral TDS sensor. |
| `FP-3` | **Open-Standard Drop-In Cartridges (Break 43x Consumable Idiot Index)** | Incumbents rely on proprietary razor-and-blade refills for >50% of LTV; additionally, IAPMO NSF 58 certifies the complete system paired with specific tested cartridges. | `BUSINESS_MODEL` | **`KEEP_HARDENED`** | Huge DTC differentiator. Use open-standard physical housings, certify OpenRO-1 with affordable NSF-58-certified refills (~$45/yr), and document that NSF performance rating applies to certified cartridges. |
| `FP-4` | **Under-Deck HX711 Load Cell + Flow Meter (Replace Patented Magnetic Float)** | Users slam heavy 2.5 kg wet glass pitchers onto the deck, which bends or drifts unprotected aluminum bar load cells and exposes strain gauges to kitchen splashes. | `PHYSICS_TRAP` | **`KEEP_HARDENED`** | Keep to clear US11940317B1, but harden with CNC/molded mechanical overload stops (at 3.5 kg), IP67 silicone potting, automatic wake-tare, and redundant Hall flow-meter cutoff. |
| `FP-5` | **Isolated BLDC Soft-Start Hydraulics + 316L Plastic-Free Post-RO Path** | Adds ~$18-$25 to unit BOM; under traditional 4.5x retail wholesale markups, that adds +$80-$110 to shelf price and hurts budget Amazon impulse conversion. | `BOM_ECONOMICS` | **`KEEP`** | Valid and winning for a premium direct-to-consumer (DTC) tier ($369-$429, like Fellow/Breville), where 1k-unit BOM of ~$105.50 yields ~71% gross margin. |

---

## Stage 5: Clean-Room Architecture & Trade-off Resolution

- **Conflict:** Ambient Glass Carafe (compact, quiet, 24V) vs. Compressor Cold + 1800W Instant Hot
  - **Resolution:** Ship v1 as 24V/96W Ambient Glass-Carafe Core; defer 1800W instant hot to v2 modular SKU. — *Avoids compressor night-time hum, +12 lb bulk, and internal plastic cold tanks that defeat the glass-carafe value prop.*
- **Conflict:** 4:1 High Water Recovery vs. Hard-Water Membrane Scaling
  - **Resolution:** Adaptive firmware adjusts flush cadence & recovery (4:1 below 250 ppm, 3:1 at 250-500 ppm, 2:1 above 500 ppm). — *Honors CaCO3 saturation physics while maximizing water efficiency for soft/moderate tap water.*

### Mechanical / Hydraulic Architecture

```mermaid
flowchart TB
    subgraph TANK["Dual-Chamber Rear Tank (4.5L)"]
        RAW["Raw Tap Chamber (3.5L)"]
        WASTE["Isolated Concentrate Chamber (1.0L)"]
    end
    RAW -->|Guided Dry-Break Coupler| SV1["SV1 Intake Solenoid (24V NC)"]
    SV1 --> TDS1["TDS1 Raw AC Probe"]
    TDS1 --> PRE["Stage 1+2: Standard 2.5x10 PP + Catalytic Carbon"]
    PRE --> PUMP["24V BLDC Quiet Pump (Shore-40A Cradle)"]
    PUMP --> RO["Stage 3: Standard 2012-300GPD RO Membrane"]
    RO -->|Concentrate + SV2 Flush/Depressurize| WASTE
    RO -->|Permeate| TDS2["TDS2 Post-RO AC Probe"]
    TDS2 --> SV3{"SV3 3-Way Zero-Creep Divert"}
    SV3 -->|"Startup Flush (TDS2 > 15 ppm)"| WASTE
    SV3 -->|"Clean (TDS2 <= 15 ppm)"| SPLIT{"0-100% Alkaline Bypass Dial"}
    SPLIT -->|Alkaline| MIN["Stage 4: Dry NSF Ca/Mg + VOC"]
    SPLIT -->|Pure RO| MIX["316L SS Mixing Tee"]
    MIN --> MIX
    MIX --> TDS3["TDS3 Final AC Probe"] --> FLOW["Hall Flow Meter"] --> UVC["275nm Quartz UV-C LED"] --> SPOUT["316L Overhanging Spout"]
    SPOUT -.->|Open Gravity Pour| GLASS["1.9L Borosilicate Carafe on Hardened HX711 Scale Deck"]
```

### Electrical & Control Architecture

```mermaid
flowchart LR
    PSU["24V 4A (96W) UL Class II Adapter"] --> BUCK["24V -> 5V / 3.3V Bucks"]
    PSU --> DRV["MOSFET PWM + Solenoid Drivers"]
    MCU["ESP32-S3-WROOM (Open Firmware)"]
    SENS["3x AC TDS + IP67 HX711 Load Cell + Hall Flow + 150PSI Transducer + Floor Leak Strip"] --> MCU
    MCU --> DRV --> ACT["BLDC Pump + SV1/SV2/SV3 + Current-Monitored UV-C LED"]
    MCU <--> UI["1.54in OLED + Rotary Dial"]
```

### Control / Firmware State Machine
1. IDLE: SV1 closed (zero gravity flood). Poll chassis leak strip at 10 Hz.
2. PRE_CHECK: Confirm leak==false, raw_tank==OK, waste_tank!=FULL, vessel tare verified on HX711.
3. ZERO_CREEP_FLUSH: Open SV1, route SV3 to Waste, pulse SV2 cross-flow flush 8s, wait until TDS2 <= 15 ppm.
4. DISPENSE: Switch SV3 to Clean, verify UV-C LED forward current, soft-ramp BLDC pump to 80 PSI, stop on target HX711 weight OR Hall volume OR vessel lift (<150ms).
5. DEPRESSURIZE: Stop pump, close SV1, open SV2 for 1.0s to bleed residual pressure into waste chamber.
6. FAULT_LOCKOUT: On leak, >120 PSI over-pressure, dry-run, or UV LED open-circuit, cut 24V actuators immediately.

---

## Stage 6: Should-Cost BOM & Hardware Economics

- **1-Unit Bench Prototype BOM:** \$560.00
- **1,000-Unit Mass Production BOM:** \$105.50 (Gross Margin @ \$369: 71.4%)
- **10,000-Unit Volume BOM:** \$79.90 (Gross Margin @ \$369: 78.3%)
- **Channel Verdict:** Viable for premium DTC at 1k volume; needs 10k volume for traditional retail.

| Subsystem | Item | Spec | Proto (USD) | 1k Mass (USD) | Sourcing |
| :--- | :--- | :--- | ---: | ---: | :--- |
| Hydraulics | **24V BLDC Quiet Booster Pump** | 3-chamber diaphragm, 1.8 L/min @ 80 PSI, PWM soft-start, <42 dBA | \$48.00 | \$14.50 | Alibaba OEM (Kemflo/Deng Yuan/Kamoer) |
| Hydraulics | **300 GPD RO Membrane (2012)** | Standard 2012-300GPD NSF-58 TFC element | \$28.00 | \$7.50 | Toray / Vontron / Amazon |
| Hydraulics | **2012 Membrane Pressure Vessel** | NSF-58 PP housing w/ double O-ring & 1/4 QC ports | \$14.00 | \$3.20 | Ningbo OEM / Amazon |
| Filtration | **Stage 1+2 Pre-Filter (PP + Catalytic Carbon)** | Standard 2.5x10in NSF-42/53 inline QC (chloramine rated) | \$16.00 | \$3.80 | Pentair / Omnipure / OEM |
| Filtration | **Stage 4 Dry Alkaline VOC + Mineral Filter** | Standard 2x10in NSF-61 Calcite/Mg-Ceramic + Coconut Carbon | \$18.00 | \$4.20 | Omnipure / Pentair / OEM |
| Hydraulics | **Solenoid Valves (SV1 Intake + SV2 Flush)** | 24V DC 1/4in QC food-grade POM/EPDM NC solenoids | \$22.00 | \$3.40 | Cixi OEM / Amazon |
| Hydraulics | **3-Way Divert Solenoid (SV3)** | 24V DC food-grade 3-way solenoid | \$18.00 | \$4.00 | Alibaba OEM / McMaster |
| Hydraulics | **Proportional Bypass Valve + Check Valves + Restrictor** | 316L SS bypass needle valve + 2x check valves + 450cc restrictor | \$15.00 | \$2.50 | John Guest / DMfit |
| Hydraulics | **Tubing, Guided Dry-Break Couplers & 316L Spout** | NSF-51 PE + platinum-cured silicone post-RO + 316L spout | \$22.00 | \$4.80 | McMaster / OEM |
| Sanitation | **Inline 275nm Quartz UV-C LED Module** | 24V flow-through quartz/316L chamber, 15-20mW, current-monitored | \$32.00 | \$8.50 | Alibaba OEM (Bolb class) |
| Electronics | **Main Control PCB (ESP32-S3 + Drivers)** | 2-layer PCBA: ESP32-S3, bucks, 5x MOSFETs, 3x AC TDS front-end | \$35.00 | \$7.80 | JLCPCB PCBA |
| Electronics | **24V 4A (96W) External Power Supply** | UL/CE/FCC Class II desktop brick, locking barrel | \$18.00 | \$4.50 | Mean Well / DigiKey |
| Sensors | **3x Inline AC TDS Probes (316L SS)** | Raw / Post-RO / Post-Mineral stainless 1/4in QC probes | \$24.00 | \$3.60 | Alibaba OEM |
| Sensors | **Hardened IP67 HX711 Load Cell (5 kg) + Stops** | Potted aluminum bar load cell w/ 3.5 kg mechanical overload stops | \$7.00 | \$1.40 | DigiKey / Alibaba |
| Sensors | **Hall Micro-Turbine Flow Meter + 150 PSI Transducer** | Food-grade 1/4in Hall flow meter + stainless pressure sensor | \$22.00 | \$4.20 | DigiKey / Alibaba OEM |
| Sensors | **Non-Contact Tank Level + Floor Leak Strip** | 2x capacitive tank level sensors + 1x chassis floor leak strip | \$12.00 | \$2.10 | Alibaba OEM / DigiKey |
| UI | **1.54in OLED Display + Rotary Encoder** | High-contrast white OLED + stainless push-rotary dial | \$12.00 | \$2.80 | DigiKey / LCSC |
| Mechanical | **Dual-Chamber Rear Tank (4.5L Tritan)** | 3.5L Raw + 1.0L Isolated Waste w/ handle & hinged lid | \$65.00 | \$5.20 | 3D print proto -> Molded Tritan |
| Mechanical | **Main Enclosure + Shore-40A Pump Cradle** | 198x350x360mm chassis, magnetic service door, silicone isolator | \$95.00 | \$9.50 | SLS proto -> ABS injection mold |
| Vessel | **Borosilicate Glass Carafe (1.9L)** | Dishwasher-safe borosilicate pitcher w/ 316L lid (zero magnets) | \$22.00 | \$4.20 | Ningbo Glass OEM |
| Packaging | **Packaging, Fasteners & Manual** | EPE foam, color carton, SS screws, rubber feet | \$15.00 | \$3.80 | Local / OEM |

---

## Stage 7: Physical Validation Plan (Closing the Final ~20% Gap)

| Test | Target Unknown | Method | Pass Criteria | Est. Cost |
| :--- | :--- | :--- | :--- | ---: |
| **NSF/ANSI 58 Pre-Compliance Challenge** | Real TDS rejection and recovery ratio at 10C-25C with open-standard 300 GPD element | Challenge 2 prototypes with 750 ppm NaCl + lead/fluoride surrogate; log TDS1/TDS2/TDS3 and waste ratio. | >= 92% TDS rejection, Post-RO TDS < 15 ppm after 10s divert, 3:1 recovery at 250 ppm. | \$1200 |
| **100,000-Cycle Hydrostatic Fatigue & Leak Cutoff** | O-ring longevity on guided dry-break coupler and manifold burst margin | Automated 0-100 PSI pressure cycling + deliberate 5 mL drip-pan spill injection. | Zero structural leaks at 100k cycles; leak strip trips SV1 + pump in < 100 ms. | \$800 |
| **Acoustic Chamber Bench Test** | Actual dBA at 1m across Shore 30A/40A/50A mounts and PWM frequencies | SPL meter at 1m in quiet room (<30 dBA floor) across startup ramp and steady 80 PSI pumping. | <= 42 dBA steady-state with zero chassis panel resonance. | \$350 |
| **Hardened Load-Cell Drop & Splash Stress Test** | HX711 zero-drift under wet 2.5 kg glass carafe impact | 1,000 repeated 2.5 kg pitcher placements + water splash cycling over 7 days. | Weight accuracy within +/-10 g; zero mechanical bend or moisture corrosion. | \$250 |
| **Remineralization pH/TDS Curve (Liters 1 to 1,500)** | Exact bypass dial calibration to eliminate day-1 pH 10 spike | Measure pH, Mg, Ca, and TDS across bypass settings (0%, 25%, 50%, 100%) over cartridge life. | Stable pH 7.8-8.6 at nominal setting from Liter 1 through Liter 1,500. | \$450 |
| **Formal Patent Counsel FTO Opinion** | Final legal clearance against US10532941B2 and US11940317B1 | Registered US patent attorney reviews final production CAD & hydraulic schematic against active claims. | Written non-infringement / FTO clearance prior to injection-mold tooling. | \$5000 |
