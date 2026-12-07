"""Shared picture graph and encoding settings for landscape exports."""


CROPS = {
    'wide': '',
    'close': ',crop=1176:662:52:28,scale=1280:720:flags=lanczos',
    'tight': ',crop=1088:612:96:54,scale=1280:720:flags=lanczos',
}

def picture_inputs(spans):
    """Build the per-span filters used by both clean and captioned exports."""
    graph = ['[0:v]scale=1280:720:flags=lanczos,split=' + str(len(spans)) + ''.join(f'[v{i}]' for i in range(len(spans)))]
    for index, span in enumerate(spans):
        crop = CROPS[span.crop]
        graph.append(f'[v{index}]trim=start_frame={span.source_in}:end_frame={span.source_out},'
                     f'setpts=PTS-STARTPTS{crop},setsar=1[V{index}]')
    return graph

def video_encode_options():
    return ['-c:v', 'libx264', '-preset', 'fast', '-crf', '20',
            '-pix_fmt', 'yuv420p', '-video_track_timescale', '30000']
