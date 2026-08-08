from setuptools import find_packages, setup

package_name = 'robotflow_g1_dance'

setup(
    name=package_name,
    version='0.0.1',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='unitree',
    maintainer_email='diego98cs@gmail.com',
    description='Service that triggers a G1 dance action with synchronized audio',
    license='Apache-2.0',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'dance_service = robotflow_g1_dance.dance_service:main',
        ],
    },
)
