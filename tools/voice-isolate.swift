// voice-isolate <in.wav> <out.wav> : the voice alone, through macOS's AUSoundIsolation ("High Quality Voice", 100% wet), rendered offline.
// Prints the effect's delay in seconds; isolate-voice.py cuts that much off the start.
import AVFoundation
import AudioToolbox
let a = CommandLine.arguments
let f = try AVAudioFile(forReading: URL(fileURLWithPath: a[1])), fmt = f.processingFormat
let e = AVAudioEngine(), p = AVAudioPlayerNode()
let u = AVAudioUnitEffect(audioComponentDescription: AudioComponentDescription(componentType: kAudioUnitType_Effect, componentSubType: 0x766f6973,
  componentManufacturer: kAudioUnitManufacturer_Apple, componentFlags: 0, componentFlagsMask: 0))
e.attach(p); e.attach(u); e.connect(p, to: u, format: fmt); e.connect(u, to: e.mainMixerNode, format: fmt)
try e.enableManualRenderingMode(.offline, format: fmt, maximumFrameCount: 4096)
guard AudioUnitSetParameter(u.audioUnit, 0, kAudioUnitScope_Global, 0, 100, 0) == noErr, AudioUnitSetParameter(u.audioUnit, 1, kAudioUnitScope_Global, 0, 0, 0) == noErr
else { fputs("this macOS has no voice isolation\n", stderr); exit(1) }
try e.start()
p.scheduleFile(f, at: nil); p.play()
var s = fmt.settings
s[AVFormatIDKey] = kAudioFormatLinearPCM; s[AVLinearPCMBitDepthKey] = 32; s[AVLinearPCMIsFloatKey] = true; s[AVLinearPCMIsNonInterleaved] = false
let o = try AVAudioFile(forWriting: URL(fileURLWithPath: a[2]), settings: s), b = AVAudioPCMBuffer(pcmFormat: e.manualRenderingFormat, frameCapacity: 4096)!
let end = f.length + AVAudioFramePosition(fmt.sampleRate)
while e.manualRenderingSampleTime < end {
  guard try e.renderOffline(min(4096, AVAudioFrameCount(end - e.manualRenderingSampleTime)), to: b) == .success else { fputs("render failed\n", stderr); exit(1) }
  try o.write(from: b)
}
print(u.auAudioUnit.latency)
