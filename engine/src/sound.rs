//! Plays what World::voices says.
use crate::voices::Voice;
use crate::world::World;
use kira::sound::static_sound::{StaticSoundData, StaticSoundHandle};
use kira::{AudioManager, AudioManagerSettings, Decibels, DefaultBackend, Panning, PlaybackRate, Tween};
use std::collections::{BTreeMap, HashMap};
use std::io::Cursor;

struct Playing {
    handle: StaticSoundHandle,
    /// What the loudspeaker was told: how loud, which side, how fast, whether it stands still and repeats, and its jumps
    told: (f32, f32, f32, bool, bool, u32),
}

pub struct Sounds {
    manager: Option<AudioManager<DefaultBackend>>,
    known: HashMap<String, StaticSoundData>,
    playing: BTreeMap<u64, Playing>,
    /// The last voice that was begun
    last: u64,
}

fn loud(volume: f32) -> Decibels {
    if volume <= 0.001 { Decibels::SILENCE } else { Decibels(20.0 * volume.min(1.0).log10()) }
}

impl Sounds {
    /// A computer without a loudspeaker only makes the game silent
    pub fn new(world: &World) -> Sounds {
        let mut known = HashMap::new();
        for sound in &world.project.sounds {
            let read = world.files.get(&sound.file).ok_or("it is missing".to_string()).and_then(|data| StaticSoundData::from_cursor(Cursor::new(data.clone())).map_err(|p| p.to_string()));
            match read {
                Ok(data) => { known.insert(sound.name.clone(), data); }
                Err(problem) => log::error!("the sound {} can't be played: {problem}", sound.file),
            }
        }
        Sounds { manager: None, known, playing: BTreeMap::new(), last: 0 }
    }

    fn begin(&mut self, voice: &Voice, told: (f32, f32, f32, bool, bool, u32)) -> Option<StaticSoundHandle> {
        let mut data = self.known.get(&voice.name)?.volume(loud(told.0)).panning(Panning(told.1)).playback_rate(PlaybackRate(told.2 as f64)).start_position(voice.at as f64);
        if told.4 { data = data.loop_region(0.0..) }
        if self.manager.is_none() {
            // Browsers only make sounds after the player did something, and it isn't needed before the first sound
            self.manager = AudioManager::new(AudioManagerSettings::default()).map_err(|p| log::warn!("no sound: {p}")).ok();
        }
        let mut handle = self.manager.as_mut()?.play(data).map_err(|p| log::warn!("{}: {p}", voice.name)).ok()?;
        if told.3 { handle.pause(Tween::default()) }
        Some(handle)
    }

    /// Makes it sound as the world is now. still: the debugger holds the game
    pub fn tick(&mut self, world: &mut World, still: bool) {
        for n in std::mem::take(&mut world.voices.stopped) {
            if let Some(mut one) = self.playing.remove(&n) { one.handle.stop(Tween::default()) }
        }
        self.playing.retain(|n, _| world.voices.all.contains_key(n));       // Those that end play to their end
        let (ear, right) = world.ear();
        for (&n, voice) in &world.voices.all {
            let (volume, side) = voice.heard(ear, right);
            let now = (volume, side, voice.speed, voice.paused || still, voice.left != 0, voice.jumps);
            match self.playing.get_mut(&n) {
                None if n > self.last => {
                    self.last = n;
                    if let Some(handle) = self.begin(voice, now) { self.playing.insert(n, Playing { handle, told: now }); }
                }
                None => {}                                      // It couldn't be played
                Some(Playing { handle, told }) => {
                    let soft = Tween::default;
                    if now.0 != told.0 { handle.set_volume(loud(now.0), soft()) }
                    if now.1 != told.1 { handle.set_panning(Panning(now.1), soft()) }
                    if now.2 != told.2 { handle.set_playback_rate(PlaybackRate(now.2 as f64), soft()) }
                    if now.3 != told.3 { if now.3 { handle.pause(soft()) } else { handle.resume(soft()) } }
                    if now.4 != told.4 && !now.4 { handle.set_loop_region(None) }
                    if now.5 != told.5 { handle.seek_to(voice.at as f64) }
                    *told = now;
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_a_wav_file() {
        let dots: Vec<u8> = (0..441i16).flat_map(|n| (n * 50).to_le_bytes()).collect();
        let mut file = b"RIFF".to_vec();
        file.extend((36 + dots.len() as u32).to_le_bytes());
        file.extend(b"WAVEfmt ");
        for part in [&16u32.to_le_bytes()[..], &1u16.to_le_bytes(), &1u16.to_le_bytes(), &44100u32.to_le_bytes(), &88200u32.to_le_bytes(), &2u16.to_le_bytes(), &16u16.to_le_bytes(), b"data", &(dots.len() as u32).to_le_bytes(), &dots] {
            file.extend_from_slice(part);
        }
        assert_eq!(crate::voices::length(&file), Some(0.01));
        assert_eq!(StaticSoundData::from_cursor(Cursor::new(file)).unwrap().frames.len(), 441);
    }

    #[test]
    fn half_as_loud() {
        assert_eq!(loud(1.0), Decibels(0.0));
        assert!((loud(0.5).0 + 6.02).abs() < 0.01);
        assert_eq!(loud(0.0), Decibels::SILENCE);
    }
}
