//! What can be heard, as the rules see it. It works without a loudspeaker too: sound.rs plays the same.
use crate::world::TICK;
use glam::Vec3;
use std::collections::BTreeMap;

#[derive(Clone, Debug)]
pub struct Voice {
    pub name: String,
    pub channel: Option<i64>,
    /// How often it still begins again. Less than 0 for ever
    pub left: i64,
    /// Where in the sound it is, and how long the sound is, in seconds
    pub at: f32,
    pub length: f32,
    /// 0 to 100
    pub volume: f32,
    /// -100 for the left side, 100 for the right one
    pub pan: f32,
    /// 1 as it is, 2 twice as fast and an octave higher
    pub speed: f32,
    pub paused: bool,
    /// Where in the world it comes from, which thing it follows, and how far it can be heard
    pub from: Option<(Vec3, i64, f32)>,
    /// Counts the jumps to another time
    pub jumps: u32,
}

impl Voice {
    /// How loud it is, 0 to 1, and on which side, -1 to 1, for somebody here with this to the right
    pub fn heard(&self, ear: Vec3, right: Vec3) -> (f32, f32) {
        let (mut loud, mut side) = (self.volume.clamp(0.0, 100.0) / 100.0, self.pan / 100.0);
        if let Some((at, _, reach)) = self.from {
            let far = at.distance(ear);
            loud *= (1.0 - far / reach.max(0.001)).clamp(0.0, 1.0).powi(2);
            // Close by it is all around, and the far ear hears something too
            side += right.dot(at - ear) / far.max(reach * 0.05).max(0.001) * 0.8;
        }
        (loud, side.clamp(-1.0, 1.0))
    }
}

#[derive(Default)]
pub struct Voices {
    pub all: BTreeMap<u64, Voice>,
    next: u64,
    /// Those that were stopped, which is not the same as having ended
    pub stopped: Vec<u64>,
}

impl Voices {
    pub fn play(&mut self, voice: Voice) {
        if let Some(c) = voice.channel { self.stop(|v| v.channel == Some(c)) }
        self.next += 1;
        self.all.insert(self.next, voice);
    }

    pub fn stop(&mut self, which: impl Fn(&Voice) -> bool) {
        let gone: Vec<u64> = self.all.iter().filter(|(_, v)| which(v)).map(|(n, _)| *n).collect();
        for n in gone {
            self.all.remove(&n);
            self.stopped.push(n);
        }
    }

    /// Of a channel, or of all
    pub fn on(&mut self, channel: Option<i64>) -> impl Iterator<Item = &mut Voice> { self.all.values_mut().filter(move |v| channel.is_none() || v.channel == channel) }

    /// place: where a thing is now
    pub fn tick(&mut self, place: impl Fn(i64) -> Option<Vec3>) {
        self.all.retain(|_, v| {
            if let Some((at, thing, _)) = &mut v.from { if let Some(now) = place(*thing) { *at = now } }
            if v.paused { return true }
            v.at += TICK * v.speed;
            while v.at >= v.length {
                if v.left == 0 { return false }
                if v.left > 0 { v.left -= 1 }
                v.at -= v.length;
            }
            true
        });
    }
}

/// How long a .wav or .ogg file is, in seconds, without reading the sound itself
pub fn length(data: &[u8]) -> Option<f32> {
    let four = |at: usize| data.get(at..at + 4).map(|b| u32::from_le_bytes(b.try_into().unwrap()));
    let seconds = if data.starts_with(b"RIFF") {
        let (mut at, mut each) = (12, 0);
        loop {
            let (name, size) = (data.get(at..at + 4)?, four(at + 4)? as usize);
            if name == b"fmt " { each = four(at + 16)? }
            if name == b"data" { break size.min(data.len() - at - 8) as f32 / each.max(1) as f32 }
            at += 8 + size + size % 2;
        }
    } else {
        let last = data.windows(4).rposition(|w| w == b"OggS")?;             // Its last page says how many dots came before
        let head = data.windows(7).position(|w| w == b"\x01vorbis")?;
        u64::from_le_bytes(data.get(last + 6..last + 14)?.try_into().unwrap()) as f32 / four(head + 12)? as f32
    };
    (seconds > 0.0).then_some(seconds)
}

#[cfg(test)]
mod tests {
    use super::*;

    pub fn voice(channel: i64, left: i64) -> Voice { Voice { name: "a".into(), channel: Some(channel), left, at: 0.0, length: 1.0, volume: 100.0, pan: 0.0, speed: 1.0, paused: false, from: None, jumps: 0 } }

    #[test]
    fn they_end_and_repeat() {
        let mut v = Voices::default();
        (v.play(voice(1, 0)), v.play(voice(2, 1)), v.play(voice(3, -1)));
        for _ in 0..62 { v.tick(|_| None) }
        assert_eq!(v.all.values().map(|v| v.channel.unwrap()).collect::<Vec<_>>(), [2, 3]);
        v.on(Some(3)).for_each(|v| v.paused = true);
        for _ in 0..62 { v.tick(|_| None) }
        assert_eq!(v.all.len(), 1);
        assert!(v.stopped.is_empty() && v.all.values().next().unwrap().at < 0.1);
        v.play(voice(3, 0));
        assert_eq!((v.all.len(), v.stopped.len()), (1, 1));
    }

    #[test]
    fn far_sounds_are_quiet() {
        let mut v = voice(1, 0);
        v.from = Some((Vec3::new(50.0, 0.0, 0.0), 0, 100.0));
        assert_eq!(v.heard(Vec3::ZERO, Vec3::X), (0.25, 0.8));
        assert_eq!(v.heard(Vec3::ZERO, Vec3::NEG_X), (0.25, -0.8));
        assert_eq!(v.heard(Vec3::new(-51.0, 0.0, 0.0), Vec3::X).0, 0.0);
    }
}
