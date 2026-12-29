//! Gamepads. The world keeps what they say now, as numbers from 1 on, and python/pads.py asks for it.
//! Listener reads the real ones: with gilrs on the desktop, and from the browser's Gamepad API. It starts when the rules ask for the first time.
use std::collections::BTreeMap;

/// The buttons in the order of browsers, which is also that of _PAD_BUTTONS in python/pads.py
pub const BUTTONS: usize = 17;
const TRIGGERS: usize = 6;

/// So far from its middle a stick counts as let go: most of them never rest quite there. The second number is all the way
const DEAD: (f32, f32) = (0.2, 0.95);
const TRIGGER_DEAD: (f32, f32) = (0.05, 0.98);

/// What a pad says: a bit for each button, and left x y, right x y (to the right and up, -1 to 1), left and right trigger (0 to 1)
#[derive(Clone, Copy, Default, PartialEq, Debug)]
pub struct Said {
    pub down: u32,
    pub sticks: [f32; 6],
}

#[derive(Default)]
struct Pad {
    name: String,
    raw: Said,
    /// Without the dead zones
    now: Said,
    /// Buttons that went down since the last tick: they count for a whole one, however short they were pressed
    tapped: u32,
}

#[derive(Default)]
pub struct Pads {
    /// Whether the rules asked for a pad yet
    pub wanted: bool,
    all: BTreeMap<usize, Pad>,
}

/// Nothing near the middle, and evenly from there to the edge
fn beyond(far: f32, (from, to): (f32, f32)) -> f32 { ((far - from) / (to - from)).clamp(0.0, 1.0) }

fn stick(x: f32, y: f32) -> [f32; 2] {
    let far = x.hypot(y);
    if !far.is_finite() || far <= DEAD.0 { return [0.0; 2] }
    let much = beyond(far, DEAD) / far;
    [x * much, y * much]
}

fn without_dead_zones(raw: Said) -> Said {
    let [a, b, c, d, left, right] = raw.sticks;
    let ([a, b], [c, d]) = (stick(a, b), stick(c, d));
    let triggers = [left, right].map(|v| if v.is_finite() { beyond(v, TRIGGER_DEAD) } else { 0.0 });
    let mut down = raw.down & ((1 << BUTTONS) - 1);
    for (n, v) in triggers.iter().enumerate() {
        if *v > 0.5 { down |= 1 << (TRIGGERS + n) }
    }
    Said { down, sticks: [a, b, c, d, triggers[0], triggers[1]] }
}

impl Pads {
    /// What a pad says now. tapped: buttons that were pressed and let go again in the meantime
    pub fn set(&mut self, number: usize, name: &str, raw: Said, tapped: u32) {
        let pad = self.all.entry(number).or_insert_with(|| Pad { name: name.replace(['\n', '\0'], " "), ..Pad::default() });
        let before = pad.now.down;
        (pad.raw, pad.now) = (raw, without_dead_zones(raw));
        pad.tapped |= pad.now.down & !before | tapped;
    }

    /// Only these are still plugged in
    pub fn keep(&mut self, there: &[usize]) { self.all.retain(|number, _| there.contains(number)) }

    pub fn tick(&mut self) {
        for pad in self.all.values_mut() { pad.tapped = 0 }
    }

    /// For playtests, where nobody has a pad. It is plugged in by using it
    pub fn change(&mut self, number: usize, change: impl FnOnce(&mut Said)) {
        let mut raw = self.all.get(&number).map_or(Said::default(), |pad| pad.raw);
        change(&mut raw);
        self.set(number, "playtest", raw, 0);
    }

    pub fn unplug(&mut self, number: usize) { self.all.remove(&number); }

    /// "buttons|x|y|x|y|trigger|trigger", or nothing if it isn't there. 0 is all of them together: each stick is the one that is pushed furthest
    pub fn tell(&mut self, number: usize) -> String {
        self.wanted = true;
        let mut told = None::<Said>;
        for (_, pad) in self.all.iter().filter(|(n, _)| number == 0 || **n == number) {
            let one = told.get_or_insert_with(Said::default);
            one.down |= pad.now.down | pad.tapped;
            for at in [0, 2] {
                let far = |s: &[f32; 6]| s[at].hypot(s[at + 1]);
                if far(&pad.now.sticks) > far(&one.sticks) { one.sticks[at..at + 2].copy_from_slice(&pad.now.sticks[at..at + 2]) }
            }
            for at in [4, 5] { one.sticks[at] = one.sticks[at].max(pad.now.sticks[at]) }
        }
        told.map_or(String::new(), |s| s.sticks.iter().fold(s.down.to_string(), |text, v| text + &format!("|{v}")))
    }

    /// "1 its name", a line for each
    pub fn names(&mut self) -> String {
        self.wanted = true;
        self.all.iter().map(|(number, pad)| format!("{number} {}\n", pad.name)).collect()
    }
}

/// Reads the real pads once for each picture. away: the window isn't in front, and what is pressed is meant for something else
#[derive(Default)]
pub struct Listener {
    #[cfg(not(target_arch = "wasm32"))]
    source: Option<Option<gilrs::Gilrs>>,
}

#[cfg(not(target_arch = "wasm32"))]
impl Listener {
    pub fn listen(&mut self, pads: &mut Pads, away: bool) {
        use gilrs::{ev::filter::axis_dpad_to_button, Axis, Button, EventType, Filter};
        const ORDER: [Button; BUTTONS] = [
            Button::South, Button::East, Button::West, Button::North, Button::LeftTrigger, Button::RightTrigger, Button::LeftTrigger2, Button::RightTrigger2, Button::Select, Button::Start,
            Button::LeftThumb, Button::RightThumb, Button::DPadUp, Button::DPadDown, Button::DPadLeft, Button::DPadRight, Button::Mode,
        ];
        if !pads.wanted { return }
        let source = self.source.get_or_insert_with(|| {
            // Its own dead zones differ from pad to pad, so ours are used
            gilrs::GilrsBuilder::new().with_default_filters(false).with_force_feedback(false).set_update_state(false).build()
                .map_err(|problem| log::warn!("no gamepads: {problem}")).ok()
        });
        let Some(source) = source else { return };
        let mut tapped = Vec::new();
        while let Some(event) = source.next_event().filter_ev(&axis_dpad_to_button, source) {
            source.update(&event);
            if let EventType::ButtonPressed(button, _) = event.event {
                if let Some(n) = ORDER.iter().position(|b| *b == button).filter(|n| !(TRIGGERS..TRIGGERS + 2).contains(n)) { tapped.push((event.id, 1 << n)) }
            }
        }
        let mut there = Vec::new();
        for (id, pad) in source.gamepads() {
            let number = usize::from(id) + 1;
            there.push(number);
            if away { pads.set(number, pad.name(), Said::default(), 0); continue }
            let mut down = 0;
            for (n, button) in ORDER.iter().enumerate() {
                if !(TRIGGERS..TRIGGERS + 2).contains(&n) && pad.is_pressed(*button) { down |= 1 << n }
            }
            let trigger = |button| pad.button_data(button).map_or(0.0, |b| b.value());
            let sticks = [pad.value(Axis::LeftStickX), pad.value(Axis::LeftStickY), pad.value(Axis::RightStickX), pad.value(Axis::RightStickY), trigger(Button::LeftTrigger2), trigger(Button::RightTrigger2)];
            pads.set(number, pad.name(), Said { down, sticks }, tapped.iter().filter(|(one, _)| *one == id).fold(0, |all, (_, bit)| all | bit));
        }
        pads.keep(&there);
    }
}

#[cfg(target_arch = "wasm32")]
impl Listener {
    pub fn listen(&mut self, pads: &mut Pads, away: bool) {
        use wasm_bindgen::JsCast;
        if !pads.wanted { return }
        // A page inside another one may not be allowed to ask
        let Some(all) = web_sys::window().and_then(|w| w.navigator().get_gamepads().ok()) else { return };
        let mut there = Vec::new();
        for pad in all.iter().filter_map(|p| p.dyn_into::<web_sys::Gamepad>().ok()).filter(|p| p.connected()) {
            let number = pad.index() as usize + 1;
            there.push(number);
            let mut said = Said::default();
            if !away {
                // Of a pad that the browser doesn't know, only what is nearly always in the same place: another axis may be a trigger, which would turn the view
                let known = pad.mapping() == web_sys::GamepadMappingType::Standard;
                for (n, button) in pad.buttons().iter().map(|b| b.unchecked_into::<web_sys::GamepadButton>()).take(if known { BUTTONS } else { 4 }).enumerate() {
                    if (TRIGGERS..TRIGGERS + 2).contains(&n) { said.sticks[n - 2] = button.value() as f32 } else if button.pressed() { said.down |= 1 << n }
                }
                for (n, value) in pad.axes().iter().take(if known { 4 } else { 2 }).enumerate() {
                    let value = value.as_f64().unwrap_or(0.0) as f32;
                    said.sticks[n] = if n % 2 == 1 { -value } else { value };                       // Browsers count downwards
                }
            }
            pads.set(number, &pad.id(), said, 0);
        }
        pads.keep(&there);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn told(pads: &mut Pads, number: usize) -> Vec<f32> { pads.tell(number).split('|').filter_map(|v| v.parse().ok()).collect() }

    #[test]
    fn dead_zones() {
        let mut pads = Pads::default();
        pads.set(1, "a", Said { down: 0, sticks: [0.12, -0.15, 0.0, 1.0, 0.03, 0.4] }, 0);
        let now = told(&mut pads, 1);
        assert_eq!(now[1..6], [0.0, 0.0, 0.0, 1.0, 0.0]);                            // The left one is as good as in the middle
        assert!(now[6] > 0.3 && now[6] < 0.4 && now[0] == 0.0, "{now:?}");
        // Slowly out of the middle: no jump at the edge of the dead zone, and never more than 1, also in a corner
        let mut last = 0.0;
        for n in 0..=100 {
            let v = n as f32 / 100.0;
            let [x, y] = stick(v, v);
            assert!(x > last - 1e-6 && x - last < 0.03 && x.hypot(y) < 1.0001, "{v} {x} {last}");
            last = x;
        }
        assert_eq!(stick(f32::NAN, 1.0), [0.0; 2]);
        pads.set(1, "a", Said { down: 0, sticks: [0.0, 0.0, 0.0, 0.0, f32::NAN, 0.9] }, 0);
        assert_eq!(told(&mut pads, 1)[0], (1 << 7) as f32);                          // A trigger is a button as well
    }

    #[test]
    fn short_presses_count_for_a_tick() {
        let mut pads = Pads::default();
        pads.set(1, "a", Said { down: 1, ..Said::default() }, 0);
        pads.set(1, "a", Said::default(), 2);
        assert_eq!(told(&mut pads, 1)[0], 3.0);
        pads.tick();
        assert_eq!(told(&mut pads, 1)[0], 0.0);
    }

    #[test]
    fn several_pads() {
        let mut pads = Pads::default();
        assert!(!pads.wanted && pads.tell(0).is_empty() && pads.wanted);
        pads.change(1, |s| { s.down = 1; s.sticks[0] = -1.0 });
        pads.change(3, |s| { s.down = 2; s.sticks[1] = 0.5; s.sticks[3] = 1.0 });
        let all = told(&mut pads, 0);
        assert_eq!((all[0], all[1], all[2], all[4]), (3.0, -1.0, 0.0, 1.0));
        assert_eq!((told(&mut pads, 3)[0], pads.tell(2).as_str(), pads.names().as_str()), (2.0, "", "1 playtest\n3 playtest\n"));
        pads.keep(&[3]);
        assert_eq!((pads.tell(1).as_str(), told(&mut pads, 0)[0]), ("", 2.0));
        pads.unplug(3);
        assert_eq!(pads.tell(0), "");
    }

    /// Works on a computer without pads, too
    #[test]
    fn starts_when_it_is_needed() {
        let (mut pads, mut listener) = (Pads::default(), Listener::default());
        listener.listen(&mut pads, false);
        assert!(listener.source.is_none());                                          // Games that don't ask don't pay
        pads.tell(0);
        for name in ["the first look for pads", "a later one"] {
            let began = std::time::Instant::now();
            listener.listen(&mut pads, false);
            println!("{name} took {:?}", began.elapsed());
        }
        assert!(listener.source.is_some());
    }
}
