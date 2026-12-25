function fixed(value) {
    if (!/^-?[0-9]+(?:\.[0-9]{1,12})?$/.test(value)) {
        throw new Error("INVALID_MEASURE");
    }
    const negative = value.startsWith("-");
    const [integer, fraction = ""] = (negative ? value.slice(1) : value).split(".");
    return BigInt(integer + fraction.padEnd(12, "0")) * (negative ? -1n : 1n);
}

function format(value, scale) {
    const text = (value < 0n ? -value : value).toString().padStart(scale + 1, "0");
    const result = scale ? text.slice(0, -scale) + "." + text.slice(-scale) : text;
    return (value < 0n ? "-" : "") + result;
}

function halfEven(numerator, denominator) {
    if (denominator < 0n) return halfEven(-numerator, -denominator);
    if (numerator < 0n) return -halfEven(-numerator, denominator);
    const floor = numerator / denominator;
    const twiceRemainder = (numerator % denominator) * 2n;
    return floor + BigInt(twiceRemainder > denominator ||
                          (twiceRemainder === denominator && floor % 2n === 1n));
}

