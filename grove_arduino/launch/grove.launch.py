from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def start(context):
    def arg(key):
        return LaunchConfiguration(key).perform(context)
    params = [arg('params_file')]
    if arg('port'):
        params.append({'serial.port': arg('port')})
    return [Node(package='grove_arduino', executable='grove_arduino_node',
                 namespace=arg('namespace'), output='screen', parameters=params,
                 arguments=['--ros-args', '--log-level', arg('log_level')])]


def generate_launch_description():
    defaults = {'namespace': 'grove', 'port': '', 'log_level': 'info',
                'params_file': PathJoinSubstitution([
                    FindPackageShare('grove_arduino'), 'config', 'grove_params.yaml'])}
    return LaunchDescription([
        DeclareLaunchArgument(key, default_value=value) for key, value in defaults.items()
    ] + [OpaqueFunction(function=start)])
