export function createReplay(model,scene){
 if(model.format!=="pathwitness-finite-demo-v1")throw Error("Unknown replay format");
 if(!Object.hasOwn(model.scenes,scene))throw Error("Unknown scene");
 return {scene,state:model.scenes[scene].start};
}
export function current(model,pos){
 const scene=model.scenes[pos.scene];
 if(!scene||!Object.hasOwn(scene.states,pos.state))throw Error("Unknown replay state");
 return scene.states[pos.state];
}
export function advance(model,pos,target){
 const state=current(model,pos);
 if(!state.next.some(e=>e.to===target))throw Error("Step is not available from this state");
 const next={scene:pos.scene,state:target};current(model,next);return next;
}
