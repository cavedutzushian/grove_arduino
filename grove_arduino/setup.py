from setuptools import setup

name = 'grove_arduino'
setup(
    name=name, version='0.1.0', packages=[name],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + name]),
        ('share/' + name, ['package.xml', 'LICENSE']),
        ('share/' + name + '/launch', ['launch/grove.launch.py']),
        ('share/' + name + '/config', ['config/grove_params.yaml']),
    ],
    install_requires=['setuptools', 'pyserial'], zip_safe=False,
    maintainer='CAVEDU', maintainer_email='service@cavedu.com',
    description='Serial bridge for Grove Beginner Kit for Arduino',
    license='MIT', tests_require=['pytest'],
    entry_points={'console_scripts': [
        'grove_arduino_node = grove_arduino.grove_arduino_node:main']},
)
