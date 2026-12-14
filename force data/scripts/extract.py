"""Extract FRI estimated wrench + per-joint external torque + joint positions from bags to npz."""
import sys, numpy as np, rosbag2_py
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message
from pathlib import Path

def extract(bag, out):
    r = rosbag2_py.SequentialReader()
    r.open(rosbag2_py.StorageOptions(uri=str(bag)), rosbag2_py.ConverterOptions('', ''))
    types = {t.name: t.type for t in r.get_all_topics_and_types()}
    want = [t for t in types if t.endswith('dynamic_joint_states') or t.endswith('/wrench')]
    r.set_filter(rosbag2_py.StorageFilter(topics=want))
    series = {}  # key -> list of (t_header, t_bag, value)
    while r.has_next():
        topic, raw, tbag = r.read_next()
        m = deserialize_message(raw, get_message(types[topic]))
        th = m.header.stamp.sec + m.header.stamp.nanosec * 1e-9
        tb = tbag * 1e-9
        if topic.endswith('/wrench'):
            w = m.wrench
            arm = topic.split('/')[2].replace('_control', '')
            for k, v in zip(['fx','fy','fz','tx','ty','tz'],
                            [w.force.x,w.force.y,w.force.z,w.torque.x,w.torque.y,w.torque.z]):
                series.setdefault(f'wrench/{arm}/{k}', []).append((th, tb, v))
        else:
            for j, iv in zip(m.joint_names, m.interface_values):
                for n, v in zip(iv.interface_names, iv.values):
                    if n in ('position', 'external_torque', 'measured_torque', 'velocity') or j == 'estimated_ft_sensor':
                        key = f'djs/{topic.split("/")[-2]}/{j}/{n}'
                        series.setdefault(key, []).append((th, tb, v))
    np.savez_compressed(out, **{k: np.array(v) for k, v in series.items()})
    print(out, len(series), 'series')

if __name__ == '__main__':
    extract(Path(sys.argv[1]), sys.argv[2])
