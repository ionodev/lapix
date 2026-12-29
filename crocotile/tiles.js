// Runs inside Crocotile 3D (see crocotile.py). Places tiles the way its own tile brush does, so that everything can be edited there.
globalThis.croc = {
  wait: (ms) => new Promise((done) => setTimeout(done, ms)),

  // Loads a picture as a tileset and gives its number
  async tileset(path) {
    const before = material.length;
    const data = require("fs").readFileSync(path).toString("base64");
    tileSet.loadImageSrc("data:image/png;base64," + data, path, require("path").basename(path), undefined);
    for (let n = 0; n < 200 && !(material.length > before && material[before].texture); n++) await croc.wait(20);
    await croc.wait(100);
    return before;
  },

  // corners: bottom left, top left, top right, bottom right, as [x, y, z]. uv: the same corners in the tileset, 0 to 1 with y up.
  // colours: one [r, g, b] for each corner, 0 to 1.
  tile(set, corners, uv, colours) {
    const geometry = tileBrush.geometry.clone();
    const { position, uv: place, color } = geometry.attributes;
    for (let n = 0; n < 4; n++) {
      position.setXYZ(n, ...corners[n]);
      place.setXY(n, ...uv[n]);
      if (colours && color) color.setXYZ(n, ...colours[n]);
    }
    const mesh = SceneUtils.createMultiMaterialObject(geometry, [material[set].texture]);
    mesh.children[0].renderOrder = 0;
    Object.assign(mesh.userData, { isTile: true, flatVisible: false, wireframeVisible: config.showWireframe, hoverVisible: false, selectedIndex: null });
    const free = () => ({ id: [-1, -1, -1, -1], weight: [0, 0, 0, 0] });
    mesh.children[0].geometry.userData = { vertexBone: [free(), free(), free(), free()] };
    mesh.name = "latticePart";
    latticeModel.part.push(mesh);
    mesh.userData.partIndex = latticeModel.part.length - 1;
    scene.add(mesh);
    mesh.updateMatrixWorld();
    latticeCloud.addCloud(latticeModel.part.length - 1);
  },

  // tiles: [set, corners, uv, colours]
  build(tiles) {
    for (const tile of tiles) croc.tile(...tile);
    dorender = true;
    return latticeModel.part.length;
  },

  // An object with bones that bend it. bones: {name, parent, at}. tiles: [set, corners, uv, colours, bends] where bends has, for each
  // corner, [[number of the bone, how much], ...]. actions: [{name, bones: {number: [[kind, axis, [[seconds, value], ...]], ...]}}]
  figure(name, bones, tiles, actions) {
    const first = latticeModel.part.length;
    const made = bones.map(({ name, at }) => boneMaster.getBoneById(boneMaster.createBone(name, true, undefined, false, true, false,
      { position: at, rotation: [0, 0, 0] }))[0]);
    bones.forEach(({ parent }, n) => { if (parent >= 0) made[parent].add(made[n]); });
    for (const [set, corners, uv, colours, bends] of tiles) {
      croc.tile(set, corners, uv, colours);
      const part = latticeModel.part[latticeModel.part.length - 1];
      part.userData.flatVisible = true;
      part.children[0].geometry.userData.vertexBone = bends.map((bend) => ({
        id: [0, 1, 2, 3].map((n) => (bend[n] ? made[bend[n][0]].id : -1)), weight: [0, 1, 2, 3].map((n) => (bend[n] ? bend[n][1] : 0)) }));
    }
    latticeModel.selected = latticeModel.part.map((_, n) => n).slice(first);
    latticeModel.refreshUV = () => {};                       // It would still look for the tiles that become the object
    try { structure.createObject(name, true, undefined, true, false, false, {}); }
    finally { delete latticeModel.refreshUV; latticeModel.selected = []; }
    const index = structure.object.length - 1, object = structure.object[index];
    structure.createInstance(index, new THREE.Vector3(), new THREE.Euler(), new THREE.Vector3(1, 1, 1), true);
    const root = object.skeleton.bones[0];
    bones.forEach(({ parent }, n) => { if (parent < 0) root.add(made[n]); });
    scene.updateMatrixWorld();
    object.skeleton.bones = [root, ...made];
    object.skeleton.calculateInverses();
    object.properties.skin.enabled = true;
    for (const tile of object.obj.children) for (let v = 0; v < 4; v++) skinMaster.updateSpecific(object, tile, v, 0);
    skinMaster.setupPrefab(object);
    for (const tile of object.instance[0].children) if (tile.userData.isTile) tile.visible = false;
    for (const action of actions) {
      const uuid = THREE.MathUtils.generateUUID();
      for (const [n, tracks] of Object.entries(action.bones)) {
        const properties = [];
        for (const [kind, axis, keys] of tracks) {
          let property = properties.find((p) => p.type === kind);
          if (!property) properties.push(property = { type: kind, expanded: false, tracks: [] });
          property.tracks.push({ component: axis, keys: keys.map(([time, value]) => ({ time, value, interpolation: "linear" })) });
        }
        made[n].userData.animation.actions.push({ type: "default", name: action.name, uuid, properties });
      }
    }
    global.c3d.panel.scene.createInstanceList();
    dorender = true;
    return object.obj.children.length;
  },

  // Looks from one place to another
  look(from, at) {
    controls.target.set(...at);
    camera.position.set(...from);
    controls.update();
    dorender = true;
  },

  async save(path) {
    require("fs").rmSync(path, { force: true });
    config.savePath = path;
    global.c3d.panel.scene.saveScene(path);
    for (let n = 0; n < 300 && !require("fs").existsSync(path); n++) await croc.wait(50);
    await croc.wait(300);
    undoRedo.changesSinceSave = 0;
    return require("fs").statSync(path).size;
  },

  // Uses the export window: sets its options, presses Export, and gives the file name in place of the file dialog
  async exportObj(path) {
    const files = require("fs");
    files.rmSync(path, { force: true });
    const dialog = document.getElementById("saveObjFile");
    let asked = false;
    dialog.click = () => { asked = true; };
    try {
      global.c3d.panel.scene.exportScene("scene");
      const option = (name, value) => {
        const element = document.getElementById(name);
        if (typeof value === "boolean") element.checked = value; else element.value = value;
      };
      option("formatType", "obj"); option("vertexColors", true); option("mergeVertices", false); option("useGroups", false);
      option("exportScale", "1"); option("exportCurrentTileset", false);
      document.getElementById("exportExportPanel").click();
      for (let n = 0; n < 1200 && !asked; n++) await croc.wait(50);
      if (!asked) throw new Error("Crocotile 3D didn't get to saving the export");
      exportObjData(path, "scene");
      for (let n = 0; n < 300 && !files.existsSync(path); n++) await croc.wait(50);
      await croc.wait(500);
    } finally { delete dialog.click; }
    return files.statSync(path).size;
  },
};
