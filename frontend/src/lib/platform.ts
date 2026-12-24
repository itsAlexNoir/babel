/** True in the Android app build (BABEL_TARGET=android); false in every other build. */
export const isAndroid = __BABEL_TARGET__ === 'android';
