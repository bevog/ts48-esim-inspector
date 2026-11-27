"""
Setup script for the TS.48 eSIM Profile Inspector.
"""

from setuptools import setup, find_packages
from pathlib import Path

# Read README
readme_file = Path(__file__).parent / 'README.md'
long_description = readme_file.read_text(encoding='utf-8') if readme_file.exists() else ''

setup(
    name='ts48-esim-inspector',
    version='2.0.0',
    description='Read eSIM/UICC profiles and compare them with GSMA TS.48 v7 or another profile',
    long_description=long_description,
    long_description_content_type='text/markdown',
    author='TS.48 Validator Development Team',
    python_requires='>=3.9',
    packages=find_packages(where='src'),
    package_dir={'': 'src'},
    include_package_data=True,
    package_data={
        '': ['../reference_data/*.json'],
    },
    install_requires=[
        'openpyxl>=3.1.0,<4.0.0',
        'pandas>=2.0.0,<3.0.0',
        'click>=8.1.0,<9.0.0',
        'jsonschema>=4.17.0,<5.0.0',
        'python-docx>=1.1.0,<2.0.0',
        'python-pptx>=0.6.23,<2.0.0',
        'pyserial>=3.5,<4.0',
    ],
    extras_require={
        'pcsc': ['pyscard>=2.0.0,<3.0.0'],
        'bridges': ['pyftdi>=0.55'],
        'dev': [
            'pytest>=7.4.0,<8.0.0',
            'pytest-cov>=4.1.0,<5.0.0',
        ],
    },
    entry_points={
        'console_scripts': [
            'ts48-validator=cli:main',
        ],
        'gui_scripts': [
            'ts48-validator-gui=gui:main',
        ],
    },
    classifiers=[
        'Development Status :: 4 - Beta',
        'Intended Audience :: Telecommunications Industry',
        'Topic :: Software Development :: Testing',
        'Topic :: System :: Hardware :: Universal Serial Bus (USB) :: Smart Card',
        'Programming Language :: Python :: 3',
        'Programming Language :: Python :: 3.8',
        'Programming Language :: Python :: 3.9',
        'Programming Language :: Python :: 3.10',
        'Programming Language :: Python :: 3.11',
        'Operating System :: Microsoft :: Windows',
        'Operating System :: POSIX :: Linux',
    ],
    keywords='esim uicc gsma ts48 validation smartcard',
)
