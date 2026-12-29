"""bin/lapix play game.py saves_play.py: saving, ending the game, starting it again and loading, also when a file is damaged"""
import json
import os
import time

real = os.path.join(os.path.expanduser("~/.local/share"), "saves-test")
folder = ask("__import__('os').environ['LAPIX_SAVES']")
file = lambda name: os.path.join(folder, name)
def read(name):
    with open(file(name), encoding="utf-8") as opened:
        return opened.read()
def damage(name, text):
    with open(file(name), "w", encoding="utf-8") as opened:
        opened.write(text)

expect(ask("evening") == {"lanterns": [], "place": None} and ask("lapix.saves()") == {}, "nothing is saved at first")
expect(ask("collect('red') and collect('bl\\u00e5')"), "both are kept")
whole = json.loads(read("evening.json"))
expect(whole["format"] == 1 and whole["game"] == "Saves test" and whole["data"]["lanterns"] == ["red", "bl\u00e5"] and "bl\u00e5" in read("evening.json"), "the file can be read by people")
expect(json.loads(read("evening.before.json"))["data"]["lanterns"] == ["red"], "the one before it is there too")

restart()
expect(ask("evening['lanterns']") == ["red", "bl\u00e5"] and len(ask("evening['place']")) == 3, "it is back after a new start")
ask("lapix.save('Kveld 2: \\u706f/..', [1, 2.5, None, True, {'a': []}, 'x' * 9, 10 ** 30])")
expect(ask("lapix.load('Kveld 2: \\u706f/..')") == [1, 2.5, None, True, {"a": []}, "x" * 9, 10 ** 30], "any name and any plain data")
expect(ask("list(lapix.saves())") == ["Kveld 2: \u706f/..", "evening"] and abs(ask("lapix.saves()['evening']") - time.time()) < 60, "saves() has the newest first")
expect(all(os.path.dirname(os.path.realpath(file(name))) == os.path.realpath(folder) for name in os.listdir(folder)), "no name leaves the folder")

# Damage
for text in ("", "{", '{"format": 1, "when": 1, "da', "[]", "null", '{"format": 1}', '{"format": 99, "when": 1, "data": 5}', "[" * 100000):
    damage("evening.json", text)
    expect(ask("lapix.load('evening')['lanterns']") == ["red"], "the one before a damaged one: %s" % text[:30])
with open(file("evening.json"), "wb") as opened:
    opened.write(b"\xff\xfe\x00")
restart()
expect(ask("evening['lanterns']") == ["red"] and "evening" in ask("lapix.saves()"), "the game starts, with the one before")
expect(ask("collect('green')") and ask("lapix.load('evening')['lanterns']") == ["red", "green"], "and saves again")
expect(json.loads(read("evening.before.json"))["data"]["lanterns"] == ["red"], "the damaged one didn't push out the good one")
with open(file("evening.damaged.json"), "rb") as opened:
    expect(opened.read() == b"\xff\xfe\x00", "but is still there")
damage("evening.json", "{"); damage("evening.before.json", "{")
restart()
expect(ask("evening") == {"lanterns": [], "place": None}, "both are damaged: the game starts from the beginning")

# As if the power had gone between the two steps of saving
ask("collect('one')"); ask("collect('two')")
os.remove(file("evening.json")); damage("evening.77.part", "{ha")
expect(ask("lapix.load('evening')['lanterns']") == ["one"] and "evening" in ask("lapix.saves()"), "half a save is never read")

# Mistakes of the rules
for data, words in (("{1: 2}", "only texts can be names"), ("[{'a': {2}}]", "bad[0]['a'] is a set"), ("float('nan')", "nan"), ("lapix.objects['Box']", "Things"), ("'\\ud800'", "half a letter")):
    expect(words in ask("wrong(lambda: lapix.save('bad', %s))" % data), "can't be saved: " + data)
expect("holds itself" in ask("wrong(lambda: (lambda a: (a.append(a), lapix.save('bad', a)))([]))"), "nor what holds itself")
expect("bad" not in ask("lapix.saves()") and "has to be a text" in ask("wrong(lambda: lapix.save(1, 2))") and "too long" in ask("wrong(lambda: lapix.save('n' * 300, 2))"), "nothing of it is there")

# Where nothing can be written
os.chmod(folder, 0o500)
expect(ask("lapix.save('late', 5)") is False and ask("lapix.load('late')") == 5, "without a disk the rules are told, and the running game still has it")
os.chmod(folder, 0o700)
expect(ask("lapix.save('late', 6)") and ask("lapix.load('late')") == 6 and os.path.exists(file("late.json")), "and later it works again")
expect(ask("lapix.forget('late')") and ask("lapix.load('late', 'none')") == "none" and not os.path.exists(file("late.json")), "forgotten")
expect(ask("lapix.forget('never')"), "forgetting what isn't there is fine")
began = time.perf_counter(); ask("[lapix.save('large', list(range(20000))) for _ in range(10)]"); print("a save of 130 KB takes %.0f ms" % ((time.perf_counter() - began) * 100))
expect(not os.path.exists(real), "the player's own folder was never touched")
